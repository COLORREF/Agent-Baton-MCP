"""Real Windows entry points with a disposable installation and a local ACP stub."""
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
import unittest

from baton_settings.services import codex


@unittest.skipUnless(os.name == "nt" and codex.tomllib, "Windows and Python 3.11+")
class Launch(unittest.TestCase):
    def test_upgrade_during_run(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            root = work / "Agent Baton 模拟安装"
            root.mkdir()
            for folder in ("src", "plugins", "baton_settings"):
                shutil.copytree(codex.ROOT / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__"))
            for name in ("baton.cmd", "stop.cmd", "configure.ps1"):
                shutil.copyfile(codex.ROOT / name, root / name)
            env = {k: v for k, v in os.environ.items() if k not in ("BATON_NODE", "BATON_CONFIG")}
            primary = env.get("BATON_TEST_PRIMARY") or shutil.which("node.exe")
            secondary = env.get("BATON_TEST_NODE") or primary
            config = root / "package.json"
            trace = work / "trace.mjs"
            trace.write_text("""
import fs from 'node:fs'
import path from 'node:path'
if(process.argv[1])fs.appendFileSync(new URL('trace.jsonl',import.meta.url),
    JSON.stringify([path.basename(process.argv[1]),process.execPath])+'\\n')
""", encoding="utf8")
            env["NODE_OPTIONS"] = "--import=" + trace.as_uri()
            entry = work / "acp.mjs"
            entry.write_text("""
import {createInterface} from 'node:readline'
import fs from 'node:fs'
import {randomUUID} from 'node:crypto'
fs.appendFileSync('children.txt',JSON.stringify([process.ppid,process.execPath])+'\\n')
const answer=(id,result)=>console.log(JSON.stringify({jsonrpc:'2.0',id,result}))
let pending
for await(const line of createInterface({input:process.stdin})){
    const {id,method,params}=JSON.parse(line)
    if(method==='initialize')answer(id,{protocolVersion:1})
    if(method==='session/new')answer(id,{sessionId:randomUUID(),
        configOptions:[{id:'model',currentValue:'stub',options:[{value:'stub'}]}]})
    if(method==='session/prompt'){
        const text=params.prompt[0].text
        fs.appendFileSync('messages.txt',text+'\\n')
        if(text.startsWith('hold'))pending=id
        else answer(id,{stopReason:'end_turn'})
    }
    if(method==='session/cancel')answer(pending,{stopReason:'cancelled'})
}
""", encoding="utf8")
            settings = {"nodePath": primary, "dsh": {"entry": str(entry), "enabled": True, "nodePath": secondary}}

            def save():
                config.write_text(json.dumps({"baton": settings}), encoding="utf-8-sig")

            def run(*args, cwd=work, overrides=None, success=True):
                result = sp.run(args, env={**env, **(overrides or {})}, cwd=cwd, capture_output=True,
                                creationflags=sp.CREATE_NO_WINDOW, timeout=20)
                self.assertEqual(result.returncode == 0, success, result.stderr[-1000:])
                return result.stdout

            def cli(*args):
                return json.loads(run(root / "baton.cmd", *args))

            save()
            fields = codex.registration(codex.desired()["command"], root / "src/node.cmd")
            shell = "powershell.exe"
            toml = run(shell, "-NoProfile", "-File", root / "configure.ps1")
            # The console code page may not represent the localized installation path.
            self.assertIn(b"node.cmd", toml)
            self.assertNotIn(b"node.exe", toml)
            alternate = work / "other.json"
            alternate.write_text(json.dumps({"nodePath": secondary}), encoding="utf8")
            run(root / "baton.cmd", "--help", overrides={"BATON_CONFIG": str(alternate)})
            run(root / "baton.cmd", "--help", overrides={"BATON_NODE": str(work / "bad/node.exe")}, success=False)
            for node in (primary, secondary):
                overrides = {"BATON_NODE": node}
                actual = run(shell, "-NoProfile", "-File", root / "src/resolve-node.ps1", overrides=overrides)
                self.assertEqual(Path(actual.strip().decode("oem")), Path(node))
            proc = sp.Popen([fields["command"], *fields["args"]], cwd=work, env=env, stdin=sp.PIPE, stdout=sp.PIPE,
                            stderr=sp.PIPE, creationflags=sp.CREATE_NO_WINDOW)
            request = {"jsonrpc": "2.0", "method": "tools/call", "id": 1, "params": {
                "name": "baton_send", "arguments": {"cwd": str(work), "message": "hold 中文", "background": True}}}
            stop = "from baton_settings.services.runtime import stop_host; stop_host()"
            run_id = None
            try:
                watchdog = threading.Timer(20, proc.kill)
                watchdog.start()
                try:
                    proc.stdin.write((json.dumps(request, ensure_ascii=False) + "\n").encode())
                    proc.stdin.flush()
                    out = proc.stdout.readline()
                finally:
                    watchdog.cancel()
                reply = json.loads(out)["result"]
                self.assertFalse(reply.get("isError"), reply)
                run_id = json.loads(reply["content"][0]["text"])["run_id"]
                _, err = proc.communicate(timeout=6)
                self.assertEqual(proc.returncode, 0, err[-1000:])
                self.assertEqual(cli("history")[0]["run_id"], run_id)
                settings["nodePath"] = secondary
                settings["idleMinutes"] = 15
                settings["dsh"]["nodePath"] = ""
                save()
                self.assertEqual(cli("wait", "--run-id", run_id, "--timeout-ms", "10")["state"], "wait_timeout")
                run(sys.executable, "-B", "-c", stop, cwd=root, success=False)
                run(root / "baton.cmd", "send", "--message", "do-not-send", success=False)
                self.assertEqual(cli("cancel", "--run-id", run_id)["state"], "cancel_requested")
                self.assertEqual(cli("wait", "--run-id", run_id)["state"], "cancelled")
                run_id = None
                again = cli("send", "--message", "new")
                self.assertEqual(cli("wait", "--run-id", again["run_id"])["state"], "turn_ended")
                self.assertEqual((work / "messages.txt").read_text("utf8").splitlines(), ["hold 中文", "new"])
                children = [json.loads(line) for line in (work / "children.txt").read_text("utf8").splitlines()]
                self.assertEqual([Path(exe) for _, exe in children], [Path(secondary), Path(secondary)])
                self.assertNotEqual(children[0][0], children[1][0])
                self.assertEqual(len(list((root / ".agent-baton/hosts").iterdir())), 1)
                records = [json.loads(line) for line in (work / "trace.jsonl").read_text("utf8").splitlines()]
                def paths(script):
                    return [Path(exe) for name, exe in records if name == script]
                self.assertEqual(paths("server.mjs"), [Path(primary)])
                self.assertEqual(paths("host.mjs"), [Path(primary), Path(secondary)])
                self.assertEqual(paths("cli.mjs")[:3], [Path(secondary), Path(primary), Path(secondary)])
                run(sys.executable, "-B", "-c", stop, cwd=root)
                time.sleep(0.4)
                self.assertEqual([r["state"] for r in cli("history")], ["turn_ended", "cancelled"])
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
                proc.stderr.close()
                if run_id:
                    cli("cancel", "--run-id", run_id)
                    cli("wait", "--run-id", run_id, "--timeout-ms", "2000")
                run(root / "stop.cmd")
                time.sleep(0.4)
