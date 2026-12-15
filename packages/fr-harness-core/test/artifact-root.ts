// The artifact root, as the TypeScript tests spell it (the core's and the OpenCode plugin's
// both import this file). A TypeScript test cannot import
// `fr.artifacts.paths`, so this is the ONE copy here, and
// tests/unit/test_tripwire_artifact_root.py pins it to that constant (spec
// 2026-12-09-quiet-cutover R47).
export const ARTIFACT_ROOT = "docs/fr";

// The root before the rename (spec 2026-12-09-quiet-cutover R48): `fr.artifacts.paths.OLD_ARTIFACT_ROOT`.
export const OLD_ARTIFACT_ROOT = "docs/superpowers";
