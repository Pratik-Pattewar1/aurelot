import type { Metadata } from "next";

import { ResetPasswordForm } from "@/features/auth/components/reset-password-form";

export const metadata: Metadata = { title: "Choose a new password" };

export default function ResetPasswordPage() {
  return (
    <div className="grid gap-8">
      <div className="grid gap-2">
        <h1 className="font-heading text-4xl tracking-tight">Choose a new password</h1>
        <p className="text-sm text-muted-foreground">You opened a password-reset link. Set a new password for your account.</p>
      </div>
      <ResetPasswordForm />
    </div>
  );
}
