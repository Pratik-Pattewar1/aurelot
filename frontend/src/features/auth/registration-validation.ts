export const MIN_PASSWORD = 8;

export type FieldErrors = Partial<Record<"fullName" | "email" | "password", string>>;

/** Figma 04 · 08 "Registration / Validation" messages. */
export function validate(fullName: string, email: string, password: string): FieldErrors {
  const out: FieldErrors = {};
  if (fullName.trim().length < 2) out.fullName = "Enter your full name.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) out.email = "Enter a valid email address.";
  if (password.length < MIN_PASSWORD) out.password = `Enter a password that meets the requirements (at least ${MIN_PASSWORD} characters).`;
  return out;
}
