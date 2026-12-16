// Arcade staff roles are permission bundles (see scripts/seed_arcade_demo.py):
// Owner = every permission, Counter = arcade:pos + arcade:play, Floor = arcade:play.
export const PERM = {
  pos: "arcade:pos",
  play: "arcade:play",
  manage: "arcade:manage",
  reports: "reports:read",
} as const;

export function homePath(permissions: ReadonlySet<string>) {
  if (permissions.has(PERM.reports)) return "/arcade";
  if (permissions.has(PERM.pos)) return "/arcade/counter";
  if (permissions.has(PERM.play)) return "/arcade/floor";
  return "/overview";
}

export function roleLabel(permissions: ReadonlySet<string>) {
  if (permissions.has(PERM.manage) && permissions.has(PERM.reports)) return "Owner";
  if (permissions.has(PERM.pos)) return "Counter staff";
  if (permissions.has(PERM.play)) return "Floor staff";
  return "Operator";
}
