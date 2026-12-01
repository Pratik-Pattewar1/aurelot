import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginForm } from "@/features/auth/components/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="grid gap-8">
      <div className="grid gap-2">
        <h1 className="font-heading text-4xl tracking-tight">Welcome back</h1>
        <p className="text-sm text-muted-foreground">Sign in to browse auctions and place sealed bids.</p>
      </div>
      {/* useSearchParams() in the form requires a Suspense boundary */}
      <Suspense>
        <LoginForm />
      </Suspense>
    </div>
  );
}
