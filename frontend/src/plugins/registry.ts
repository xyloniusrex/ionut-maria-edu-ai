import { onedrivePlugin } from "./onedrive";
import { FrontendPlugin } from "./types";

/** All frontend-only plugins (ones with no backend token involved). Add a
 * new entry here — nothing else needs to change for it to show up in
 * Settings or in ExportActions. */
export const FRONTEND_PLUGINS: FrontendPlugin[] = [onedrivePlugin];
