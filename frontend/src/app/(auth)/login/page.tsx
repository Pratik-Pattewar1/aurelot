import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthHeading } from "@/features/auth/components/auth-ui";
import { LoginForm } from "@/features/auth/components/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="grid gap-5">
      <AuthHeading title="Sign in" />
      {/* useSearchParams() in the form requires a Suspense boundary */}
      <Suspense>
        <LoginForm />
      </Suspense>
    </div>
  );
}
