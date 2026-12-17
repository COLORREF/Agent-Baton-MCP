import http from 'node:http'
const port=Number(process.argv[process.argv.indexOf('--port')+1])
http.createServer((req,res)=>{
  if(req.url!=='/api/v1/auth/account/status')process.exit(2)
  res.writeHead(200,{'content-type':'application/json'})
  res.end(JSON.stringify({data:{authenticated:false}}))
}).listen(port,'127.0.0.1')
