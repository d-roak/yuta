import net from "node:net";
const [listen, target] = process.argv.slice(2, 4).map(Number);
const bind = process.argv[4] || "127.0.0.1";
net.createServer((c) => {
  const u = net.connect({ port: target, host: "localhost" });
  c.pipe(u).pipe(c);
  c.on("error", () => u.destroy());
  u.on("error", () => c.destroy());
}).listen(listen, bind);
