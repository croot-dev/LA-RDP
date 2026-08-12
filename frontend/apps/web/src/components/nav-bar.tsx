import Link from "next/link";

export type NavItem = { id: string; label: string; path: string };

export function NavBar({ brand, items }: { brand: string; items: NavItem[] }) {
  return (
    <nav>
      <strong>{brand}</strong>
      {items.map((item) => (
        <Link key={item.id} href={item.path}>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
