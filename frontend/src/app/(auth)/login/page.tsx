import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthHeading } from "@/features/auth/components/auth-ui";
import { LoginForm } from "@/features/auth/components/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="grid gap-8">
      <AuthHeading title="Sign in" description="Welcome back. Continue with your account." />
      {/* useSearchParams() in the form requires a Suspense boundary */}
      <Suspense>
        <LoginForm />
      </Suspense>
    </div>
  );
}
