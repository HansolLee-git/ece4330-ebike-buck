import xmlrpc.client

server = xmlrpc.client.ServerProxy("http://localhost:1080/RPC2")
print(server.plecs.statistics())