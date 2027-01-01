"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Columns } from "@/components/account/columns";
import { DeleteAccountCard } from "@/components/account/delete-account";
import { AppearanceCard, DisplayNameCard } from "@/components/account/profile";
import { SignInCard } from "@/components/account/sign-in";
import { BadgesCard } from "@/components/badges";
import { DeliverySettings } from "@/components/delivery-settings";
import { GespraecheCard } from "@/components/gespraeche-settings";
import { PasskeysCard } from "@/components/konto-passkeys";
import { McpCard } from "@/components/mcp-zugang";
import { NotizenVerwalten } from "@/components/notiz/notizen-verwalten";
import { PageHeader } from "@/components/ui";
import { ReiterLeiste, ReiterTafel } from "@/components/ui/reiter";
import { ACCOUNT_SECTIONS, accountHref, accountSection, type AccountSection } from "@/lib/account-sections";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { hatRecht } from "@/lib/rechte";
import Loading from "./loading";

/** „Mein Konto“ in vier Reitern (DESIGNSPRACHE § 6, „Mein Konto“). Bis 12/2026
 *  standen zehn Karten untereinander, am Telefon sechs Bildschirme lang. */
export default function AccountPage() {
  return (
    // `useSearchParams` below: without this boundary `next build` aborts.
    <Suspense fallback={<Loading />}>
      <Account />
    </Suspense>
  );
}

const PANELS: Record<AccountSection, () => React.ReactNode> = {
  profil: () => <Columns left={<><DisplayNameCard /><AppearanceCard /></>} right={<BadgesCard />} />,
  benachrichtigungen: () => <DeliverySettings />,
  anmeldung: () => <SignIn />,
  daten: () => <Data />,
};

function Account() {
  const { user } = useAuth();
  const active = accountSection(useSearchParams());
  // A tab is built on its first visit and stays from then on: a key or an
  // emergency code that is shown only once must survive a look at the next tab.
  const [seen, setSeen] = useState<AccountSection[]>([active]);
  if (!seen.includes(active)) setSeen([...seen, active]);

  return (
    <div>
      <PageHeader title="Mein Konto" description={user?.email} />
      <ReiterLeiste
        reiter={[...ACCOUNT_SECTIONS]}
        aktiv={active}
        // Not `router.replace`: that would ask the server for the page again.
        onChange={(id) => window.history.replaceState(null, "", accountHref(id))}
        label="Bereiche deines Kontos"
        className="mt-4"
        knopf="min-h-11 px-2 sm:px-4 sm:text-sm"
      />
      {ACCOUNT_SECTIONS.map(({ id }) => {
        const Panel = PANELS[id];
        return (
          <ReiterTafel key={id} id={id} aktiv={active} bleibt={seen.includes(id)} className="mt-6">
            <Panel />
          </ReiterTafel>
        );
      })}

      {/* Pflicht-Links für Handy-Web und App (der Seiten-Fuß ist mobil aus):
          über den Konto-Tab jederzeit in zwei Tipps erreichbar. Darüber die
          Abgrenzung zur Stadt — in der App ist der Konto-Tab die einzige Stelle,
          an der ein Fuß überhaupt steht (App-Store-Guideline 5.2). */}
      <p className="mt-8 text-balance text-center text-xs leading-relaxed text-muted-foreground desk:hidden">
        Ratslotse ist ein privates Bürgerprojekt und kein Angebot der Stadt Oldenburg.
      </p>
      <p className="mt-2 text-center text-xs text-muted-foreground desk:hidden">
        <a href="/impressum" className="hover:text-foreground">Impressum</a>
        {" · "}
        <a href="/datenschutz" className="hover:text-foreground">Datenschutz</a>
        {" · "}
        <a href="/changelog" className="hover:text-foreground">Changelog</a>
        {" · "}
        <a href="/barrierefreiheit" className="hover:text-foreground">Barrierefreiheit</a>
        {" · "}
        <a href="/docs" className="hover:text-foreground">Technik-Doku</a>
      </p>
    </div>
  );
}

function SignIn() {
  const withPasskeys = useFeature("passkey-anmeldung");
  return <Columns left={<SignInCard />} right={withPasskeys && <PasskeysCard />} />;
}

function Data() {
  const { user } = useAuth();
  const withNotes = useFeature("notizen");
  const mcp = useFeature("mcp-server");
  const withMcp = mcp && hatRecht(user, "mcp");
  return (
    <div className="space-y-6">
      {withMcp
        ? <Columns left={<><GespraecheCard />{withNotes && <NotizenVerwalten />}</>} right={<McpCard />} />
        : <Columns left={<GespraecheCard />} right={withNotes && <NotizenVerwalten />} />}
      <DeleteAccountCard />
    </div>
  );
}
