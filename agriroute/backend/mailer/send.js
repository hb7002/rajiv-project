// Sends one OTP email. The Python server passes {"to", "code"} on standard input.
const nodemailer = require("nodemailer");

const { lookup } = require("node:dns/promises");

async function main() {
  const verifyOnly = process.argv.includes("--verify");
  let input = "";

  const { EMAIL_USER: user, EMAIL_PASS: pass, SMTP_HOST: host } = process.env;

  let options;
  if (host) {
    const local = host === "localhost" || host === "127.0.0.1"; // only for testing
    options = { host, port: Number(process.env.SMTP_PORT || 587), secure: false, requireTLS: !local };
    if (!local) options.auth = { user, pass };
  } else {
    // Use the operating system resolver and keep Gmail hostname verification for TLS.
    const name = "smtp.gmail.com";
    const { address } = await lookup(name, { family: 4 });
    options = { host: address, port: 465, secure: true, tls: { servername: name },
                auth: { user, pass } };
  }

  const transport = nodemailer.createTransport(options);
  if (verifyOnly) {
    await transport.verify();
    console.log("SMTP login OK. No email sent.");
    return;
  }
  for await (const chunk of process.stdin) input += chunk;
  const { to, code } = JSON.parse(input);
  await transport.sendMail({
    from: `AgriRoute <${user}>`,
    to,
    subject: "Your AgriRoute code",
    text: `Your AgriRoute code is ${code}. It works for 5 minutes. Do not share it.`,
  });
}

main().catch((err) => {
  console.error(err.message);
  process.exit(1);
});
