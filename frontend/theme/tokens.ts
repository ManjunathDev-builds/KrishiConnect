export const colors = {
  // Premium forest-green & fresh-green agricultural identity
  primary: "#14532D",       // Deep forest green
  primaryFresh: "#16A34A",  // Fresh leaf green
  primaryDark: "#0F3D21",
  primaryLight: "#ECFDF3",
  primarySoft: "#D1FAE5",

  // Earthy & harvest accents
  accent: "#D97706",        // Harvest amber
  accentLight: "#FEF3C7",
  earth: "#78350F",

  // Warm white & light earthy backgrounds
  background: "#FAFBF7",
  surface: "#FFFFFF",
  surfaceMuted: "#F2F6F3",
  surfaceWarm: "#F7F5EE",

  // Typography
  text: "#111827",
  textSecondary: "#374151",
  textMuted: "#6B7280",
  textOnPrimary: "#FFFFFF",

  // Borders & semantic states
  border: "#DCE5DF",
  borderStrong: "#B8C9BE",
  success: "#15803D",
  successLight: "#DCFCE7",
  warning: "#B45309",
  warningLight: "#FEF3C7",
  danger: "#B91C1C",
  dangerLight: "#FEE2E2",
  info: "#0369A1",
  infoLight: "#E0F2FE",
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 48,
} as const;

export const radius = {
  sm: 8,
  md: 12,
  lg: 16,
  xl: 22,
  full: 9999,
} as const;

export const shadows = {
  card: {
    shadowColor: "#0F3D21",
    shadowOpacity: 0.06,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 2,
  },
  elevated: {
    shadowColor: "#0F3D21",
    shadowOpacity: 0.1,
    shadowRadius: 20,
    shadowOffset: { width: 0, height: 8 },
    elevation: 4,
  },
} as const;

export const typography = {
  hero: { fontSize: 32, fontWeight: "800" as const, color: colors.text, letterSpacing: -0.5 },
  title: { fontSize: 24, fontWeight: "800" as const, color: colors.text, letterSpacing: -0.3 },
  heading: { fontSize: 18, fontWeight: "700" as const, color: colors.text },
  subheading: { fontSize: 15, fontWeight: "600" as const, color: colors.text },
  body: { fontSize: 15, fontWeight: "400" as const, color: colors.text, lineHeight: 22 },
  caption: { fontSize: 13, fontWeight: "400" as const, color: colors.textMuted, lineHeight: 18 },
} as const;
