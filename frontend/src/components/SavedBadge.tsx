import { downloadUrl } from "../api";

interface Props {
  savedPath: string | null;
  displayPath: string | null;
  status: string | null;
}

export default function SavedBadge({ savedPath, displayPath, status }: Props) {
  if (!displayPath && !status) return null;
  return (
    <div className="saved-badge">
      {displayPath && (
        <span>
          💾 Salvat în <code>{displayPath}</code>
        </span>
      )}
      {savedPath && (
        <a className="saved-download" href={downloadUrl(savedPath)} target="_blank" rel="noreferrer">
          ⬇️ Descarcă fișierul
        </a>
      )}
      {status && <span className="saved-status">{status}</span>}
    </div>
  );
}
