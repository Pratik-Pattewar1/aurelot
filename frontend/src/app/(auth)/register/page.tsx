import type { Metadata } from "next";
import { Suspense } from "react";

import { RegisterForm } from "@/features/auth/components/register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  // The heading lives in the form: after sign-up it becomes "Verify your email." (Figma 04 · 07).
  return (
    <Suspense>
      <RegisterForm />
    </Suspense>
  );
}
