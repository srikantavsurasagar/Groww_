export const DISCLAIMER_TEXT = "Facts-only. No investment advice.";

export function Disclaimer({ variant = "footer" }: { variant?: "header" | "footer" }) {
  return (
    <p className={`disclaimer disclaimer--${variant}`} role="note">
      {DISCLAIMER_TEXT}
    </p>
  );
}
