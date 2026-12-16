/** The first administrator: pnpm create-operator <e-mail> <name>. The others are created on the site. */
import { disconnect } from "../src/lib/db.ts";
import { createOperator } from "../src/lib/operators.ts";

const [email, ...name] = process.argv.slice(2);
if (!email || !name.length) {
  console.error("pnpm create-operator <e-mail> <name>");
  process.exit(1);
}
try {
  console.log(`Temporary password: ${await createOperator(email, name.join(" "), "admin", "Serveur")}`);
} catch (error) {
  console.error((error as Error).message);
  process.exitCode = 1;
}
await disconnect();
