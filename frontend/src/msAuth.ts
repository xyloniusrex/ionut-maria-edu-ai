import { AccountInfo, InteractionRequiredAuthError, PublicClientApplication } from "@azure/msal-browser";

// Azure AD app registration (SPA platform, redirect URI = this app's own
// origin). Public client — no secret, PKCE handled internally by msal.
const MS_CLIENT_ID = "df751f61-30a3-41bc-9fa2-9e428e5d2284";
const GRAPH_SCOPES = ["Files.ReadWrite"];

export const msalInstance = new PublicClientApplication({
  auth: {
    clientId: MS_CLIENT_ID,
    authority: "https://login.microsoftonline.com/common",
    redirectUri: window.location.origin,
  },
  cache: {
    cacheLocation: "localStorage",
  },
});

let initPromise: Promise<void> | null = null;
function ensureInitialized(): Promise<void> {
  if (!initPromise) initPromise = msalInstance.initialize();
  return initPromise;
}

export async function getMicrosoftAccount(): Promise<AccountInfo | null> {
  await ensureInitialized();
  return msalInstance.getAllAccounts()[0] || null;
}

export async function connectMicrosoft(): Promise<AccountInfo> {
  await ensureInitialized();
  const result = await msalInstance.loginPopup({ scopes: GRAPH_SCOPES });
  if (!result.account) throw new Error("Autentificarea Microsoft nu a returnat un cont.");
  return result.account;
}

export async function disconnectMicrosoft(): Promise<void> {
  await ensureInitialized();
  const account = msalInstance.getAllAccounts()[0];
  if (!account) return;
  await msalInstance.logoutPopup({ account }).catch(() => {
    // best-effort — local cache is cleared by msal regardless of whether
    // the popup logout round-trip itself succeeds
  });
}

async function getGraphToken(): Promise<string> {
  await ensureInitialized();
  const account = msalInstance.getAllAccounts()[0];
  if (!account) throw new Error("Contul Microsoft nu este conectat.");
  try {
    const result = await msalInstance.acquireTokenSilent({ scopes: GRAPH_SCOPES, account });
    return result.accessToken;
  } catch (err) {
    if (err instanceof InteractionRequiredAuthError) {
      const result = await msalInstance.acquireTokenPopup({ scopes: GRAPH_SCOPES, account });
      return result.accessToken;
    }
    throw err;
  }
}

export interface OneDriveUploadResult {
  webUrl: string;
  name: string;
}

/** Uploads `blob` to the signed-in user's OneDrive root as `filename`
 * (overwriting if it already exists at that exact path) and returns the
 * webUrl to open it directly in PowerPoint/Word/Office Online. Uses the
 * simple (non-resumable) Graph upload, fine for files well under 4MB —
 * which these generated .pptx files are. */
export async function uploadToOneDrive(filename: string, blob: Blob): Promise<OneDriveUploadResult> {
  const token = await getGraphToken();
  const safeName = encodeURIComponent(filename);
  const res = await fetch(`https://graph.microsoft.com/v1.0/me/drive/root:/${safeName}:/content`, {
    method: "PUT",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    },
    body: blob,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Microsoft Graph a răspuns ${res.status}: ${text.slice(0, 300)}`);
  }
  const data = await res.json();
  return { webUrl: data.webUrl, name: data.name };
}
