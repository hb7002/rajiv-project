// Sends one OTP email. The Python server passes {"to", "code"} on standard input.
const nodemailer = require("nodemailer");

async function main() {
  let input = "";
  for await (const chunk of process.stdin) input += chunk;
  const { to, code } = JSON.parse(input);
  const { EMAIL_USER: user, EMAIL_PASS: pass, SMTP_HOST: host } = process.env;

  let options = { service: "gmail", auth: { user, pass } };
  if (host) {
    const local = host === "localhost" || host === "127.0.0.1"; // only for testing
    options = { host, port: Number(process.env.SMTP_PORT || 587), secure: false, requireTLS: !local };
    if (!local) options.auth = { user, pass };
  }

  await nodemailer.createTransport(options).sendMail({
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
