import { HaushaltSeite } from "@/components/haushalt/server-seite";
import View from "./view";

/** For guests the page comes from the server with its data
 *  (components/haushalt/server-seite.tsx, lib/haushalt-ssr.ts). */
export default function Page() {
  return <HaushaltSeite route="/haushalt/investitionen"><View /></HaushaltSeite>;
}
