import type { Metadata } from "next";
import { Suspense } from "react";

import { RegisterForm } from "@/features/auth/components/register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <div className="grid gap-8">
      <div className="grid gap-2">
        <h1 className="font-heading text-4xl tracking-tight">Create your account</h1>
        <p className="text-sm text-muted-foreground">
          Join as a User to bid, or as an Admin to run your own auctions.
        </p>
      </div>
      {/* useSearchParams() (return URL) requires a Suspense boundary */}
      <Suspense>
        <RegisterForm />
      </Suspense>
    </div>
  );
}
