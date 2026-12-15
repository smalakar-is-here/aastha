"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion, useScroll, useSpring } from "framer-motion";
import { LayoutDashboard, LogOut, Menu, X } from "lucide-react";
import AasthaLogo from "@/components/brand/AasthaLogo";
import { getDashboardPath, useAuth } from "@/context/AuthContext";

const NAV_LINKS = [
  { label: "Verified Causes", href: "/#causes" },
  { label: "How It Works", href: "/#how-it-works" },
  { label: "Public Audit", href: "/audit" },
  { label: "Stories", href: "/#stories" },
];

export default function Navbar() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, {
    stiffness: 180,
    damping: 28,
    restDelta: 0.001,
  });

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 36);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function handleLogout() {
    logout();
    setMobileOpen(false);
    router.push("/");
  }

  const dashboardHref = user ? getDashboardPath(user.role) : "/dashboard";

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-colors duration-300 ${
        scrolled
          ? "border-b border-slate-200/80 bg-[#FAF9F7]/95 shadow-sm backdrop-blur-md"
          : "border-b border-white/10 bg-[#0E172A]/85 backdrop-blur-md"
      }`}
    >
      <motion.div
        style={{ scaleX, transformOrigin: "0%" }}
        className="pointer-events-none absolute right-0 bottom-0 left-0 h-[2px] bg-gradient-to-r from-[#D94E34] via-[#EA6A52] to-[#2563EB]"
      />

      <div className="mx-auto flex h-[76px] w-full max-w-[1520px] items-center justify-between px-4 sm:px-6 lg:px-10 xl:px-14">
        <Link href="/" aria-label="Aastha Home">
          <AasthaLogo variant={scrolled ? "dark" : "light"} />
        </Link>

        <nav className="hidden items-center gap-9 md:flex">
          {NAV_LINKS.map((link) => (
            <Link
              key={link.label}
              href={link.href}
              className={`text-sm font-medium transition-colors ${
                scrolled
                  ? "text-slate-600 hover:text-[#0E172A]"
                  : "text-slate-200 hover:text-white"
              }`}
            >
              {link.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          {user ? (
            <>
              <Link
                href={dashboardHref}
                className="inline-flex items-center gap-2 rounded-full bg-[#D94E34] px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-[#D94E34]/20 transition-all hover:bg-[#BF3F27]"
              >
                <LayoutDashboard className="h-4 w-4" />
                My Dashboard
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold transition-colors ${
                  scrolled
                    ? "text-slate-600 hover:bg-slate-200/60 hover:text-[#0E172A]"
                    : "text-slate-200 hover:bg-white/10 hover:text-white"
                }`}
              >
                <LogOut className="h-4 w-4" />
                Sign Out
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className={`rounded-full px-4 py-2 text-sm font-semibold transition-colors ${
                  scrolled
                    ? "text-[#0E172A] hover:bg-slate-200/60"
                    : "text-slate-100 hover:bg-white/10"
                }`}
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="rounded-full bg-[#D94E34] px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-[#D94E34]/20 transition-all hover:bg-[#BF3F27]"
              >
                Start a Fundraiser
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label="Toggle Menu"
          className={`inline-flex items-center justify-center rounded-xl border p-2 md:hidden ${
            scrolled
              ? "border-slate-300 text-[#0E172A]"
              : "border-white/20 text-white"
          }`}
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-200 bg-[#FAF9F7] px-4 py-5 shadow-xl md:hidden">
          <div className="flex flex-col gap-2">
            {NAV_LINKS.map((link) => (
              <Link
                key={link.label}
                href={link.href}
                onClick={() => setMobileOpen(false)}
                className="rounded-xl px-3 py-2.5 text-sm font-medium text-[#111827] hover:bg-slate-200/60"
              >
                {link.label}
              </Link>
            ))}
            <div className="mt-3 grid grid-cols-2 gap-2 border-t border-slate-200 pt-4">
              {user ? (
                <>
                  <Link
                    href={dashboardHref}
                    onClick={() => setMobileOpen(false)}
                    className="rounded-full bg-[#D94E34] px-4 py-2.5 text-center text-sm font-semibold text-white"
                  >
                    My Dashboard
                  </Link>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="rounded-full border border-slate-300 px-4 py-2.5 text-center text-sm font-semibold text-[#0E172A]"
                  >
                    Sign Out
                  </button>
                </>
              ) : (
                <>
                  <Link
                    href="/login"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-full border border-slate-300 px-4 py-2.5 text-center text-sm font-semibold text-[#0E172A]"
                  >
                    Sign In
                  </Link>
                  <Link
                    href="/register"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-full bg-[#D94E34] px-4 py-2.5 text-center text-sm font-semibold text-white"
                  >
                    Start a Fundraiser
                  </Link>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}