"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/configuracion", label: "Configuración" },
  { href: "/scraper", label: "Scraper en vivo" },
];

export default function Nav() {
  const path = usePathname();
  return (
    <header className="nav">
      <div className="container nav-inner">
        <Link href="/" className="brand">
          <img src="/icons/icon-192.png" alt="" width={28} height={28} />
          <span>
            Monitor <b>FX</b>
          </span>
        </Link>
        <nav className="tabs">
          {LINKS.map((l) => (
            <Link key={l.href} href={l.href} className={path === l.href ? "tab active" : "tab"}>
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
