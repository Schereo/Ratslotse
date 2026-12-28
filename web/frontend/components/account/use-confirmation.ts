"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { appleSignInAvailable } from "@/lib/apple";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { kontoPasskeysLaden } from "@/lib/passkey";

/** How this account confirms deletion and a change of address: with its
 *  password; without one through Apple, where that is at hand; otherwise with
 *  a passkey, if it has one (the list of the card "Passkeys", no second fetch). */
export function useConfirmation() {
  const { user } = useAuth();
  const withPasskeys = useFeature("passkey-anmeldung");
  const hasPassword = user?.has_password !== false;
  const [applePossible, setApplePossible] = useState(false);
  useEffect(() => setApplePossible(appleSignInAvailable()), []);
  const { data } = useQuery({
    queryKey: ["konto-passkeys"], queryFn: kontoPasskeysLaden, enabled: withPasskeys && !hasPassword,
  });
  const appleHere = !!user?.apple_linked && applePossible;
  const byPasskey = !hasPassword && withPasskeys && !appleHere && (data?.passkeys.length ?? 0) > 0;
  return { hasPassword, applePossible, byPasskey };
}
