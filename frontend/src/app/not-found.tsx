import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex flex-col items-center justify-center h-64 gap-4">
      <h2 className="text-xl font-bold">Page Not Found</h2>
      <Link href="/" className="text-[var(--accent-foreground)] hover:underline">
        Back to Dashboard
      </Link>
    </div>
  );
}
