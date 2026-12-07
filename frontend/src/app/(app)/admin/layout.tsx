/* Figma 07: the Admin workspace sits on a Stone page; panels are white. */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-1 flex-col bg-stone [&>section:first-child]:border-b-0">{children}</div>;
}
