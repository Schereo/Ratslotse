/* What this browser can do with passkeys, and whether one was used here before.

   The sign-in page asks these questions to decide what comes first. Until
   12/2026 the passkey button was the big one for everybody, although nobody
   had a passkey yet: one tap, an empty system dialog, a dead end. */

/** Set after signing in with a passkey or creating one on this device. Stays
 *  after signing out; that is when it is needed. */
const HERE = "ratslotse:passkey-hier";
/** „Nein“ to the question on „Heute“ (components/passkey-ask.tsx). */
const DECLINED = "ratslotse:passkey-nein";
/** This tab signed in with a password, the one moment to ask. */
const PASSWORD_LOGIN = "ratslotse:mit-passwort";

type Kind = "localStorage" | "sessionStorage";

function read(kind: Kind, key: string): boolean {
  try { return window[kind].getItem(key) === "1"; } catch { return false; }
}

function write(kind: Kind, key: string, on: boolean): void {
  try {
    if (on) window[kind].setItem(key, "1");
    else window[kind].removeItem(key);
  } catch { /* locked storage: then the page simply starts with e-mail */ }
}

export const passkeyUsedHere = () => read("localStorage", HERE);
export const rememberPasskeyHere = (on: boolean) => write("localStorage", HERE, on);
export const passkeyDeclined = () => read("localStorage", DECLINED);
export const declinePasskey = () => write("localStorage", DECLINED, true);
export const signedInWithPassword = () => read("sessionStorage", PASSWORD_LOGIN);
export const rememberPasswordLogin = (on: boolean) => write("sessionStorage", PASSWORD_LOGIN, on);

/** Browsers inside other apps (Instagram, Facebook, TikTok …). They know the
 *  interface but cannot reach the device's passkeys: the button would fail
 *  there every time, and a link in our Instagram profile opens exactly there. */
export function isInAppBrowser(ua: string): boolean {
  return /Instagram|FBAN|FBAV|FB_IAB|Messenger|musical_ly|BytedanceWebview|TikTok|Snapchat|LinkedInApp|Pinterest\/|Line\/|MicroMessenger|; wv\)/i.test(ua);
}

type Capabilities = {
  isUserVerifyingPlatformAuthenticatorAvailable?: () => Promise<boolean>;
  isConditionalMediationAvailable?: () => Promise<boolean>;
};

const capabilities = () => (typeof window === "undefined" ? undefined
  : window.PublicKeyCredential as unknown as Capabilities | undefined);

/** Can this device keep a passkey itself (Face ID, Touch ID, Windows Hello)?
 *  Without it, creating one means a second device or a security key. */
export async function deviceKeepsPasskeys(): Promise<boolean> {
  try { return await capabilities()?.isUserVerifyingPlatformAuthenticatorAvailable?.() ?? false; } catch { return false; }
}

/** Can the browser offer passkeys among the suggestions of the e-mail field? */
export async function canSuggestPasskeys(): Promise<boolean> {
  try { return await capabilities()?.isConditionalMediationAvailable?.() ?? false; } catch { return false; }
}
