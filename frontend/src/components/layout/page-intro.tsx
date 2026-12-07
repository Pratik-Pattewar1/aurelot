import Link from "next/link";

import { cn } from "@/lib/utils";

/*
 * Page introduction band (Figma 05–08): Stone background, mono breadcrumb in Oxblood,
 * Libre Caslon title and a short description. `aside` holds a right-aligned note or actions.
 */
export function PageIntro({
  crumbs,
  title,
  description,
  aside,
  children,
  className,
}: {
  crumbs?: { label: string; href?: string }[];
  title: React.ReactNode;
  description?: React.ReactNode;
  aside?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("border-b border-plinth/70 bg-stone", className)}>
      <div className="page-container grid gap-6 py-8 sm:py-10">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="grid min-w-0 gap-3">
            {crumbs && crumbs.length > 0 && (
              <nav aria-label="Breadcrumb" className="eyebrow flex flex-wrap items-center gap-2 text-oxblood">
                {crumbs.map((c, i) => (
                  <span key={`${c.label}-${i}`} className="inline-flex items-center gap-2">
                    {i > 0 && <span aria-hidden>/</span>}
                    {c.href ? <Link href={c.href} className="hover:underline">{c.label}</Link> : <span>{c.label}</span>}
                  </span>
                ))}
              </nav>
            )}
            <h1 className="font-heading text-4xl leading-[1.05] tracking-tight break-words sm:text-5xl">{title}</h1>
            {description && <p className="max-w-2xl text-muted-foreground sm:text-lg">{description}</p>}
          </div>
          {aside && <div className="min-w-0">{aside}</div>}
        </div>
        {children}
      </div>
    </section>
  );
}

/** Standard page body below an intro band. */
export function PageBody({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("page-container py-8 sm:py-10", className)}>{children}</div>;
}
