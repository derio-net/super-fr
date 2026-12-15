// Preloaded before every test file (bunfig.toml): pin the pre-9.2 side of S1's transition
// (spec 2026-11-28-s1-followups R10). The core reads its release from the adapter
// (marker.ts `setReleaseSource`); no adapter runs here, so the suite names 9.1.0, and a test
// of the ended side names its own release.
import { setReleaseSource } from "../src/marker";

export const OPEN_RELEASE = (): string => "9.1.0";
setReleaseSource(OPEN_RELEASE);
delete process.env.FR_OLD_PATHS;
