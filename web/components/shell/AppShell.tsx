"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";
import { ErrorState } from "@/components/ui/ErrorState";
import { Skeleton } from "@/components/ui/Skeleton";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

const SIDEBAR_KEY = "ai-hub:sidebar-collapsed";

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem(SIDEBAR_KEY) === "1");
    } catch {
      /* navegador sem storage: segue expandida */
    }
  }, []);

  function toggle() {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SIDEBAR_KEY, next ? "1" : "0");
      } catch {
        /* preferência não persistida; não é erro de uso */
      }
      return next;
    });
  }

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["me"],
    queryFn: api.me,
    retry: false,
  });

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) router.push("/login");
  }, [error, router]);

  if (isLoading) {
    return (
      <div className="flex h-dvh flex-col">
        <div className="flex h-[var(--spacing-topbar)] items-center gap-3 border-b px-3">
          <Skeleton className="h-6 w-6" />
          <Skeleton className="h-8 max-w-md flex-1" />
        </div>
        <div className="flex flex-1">
          <div className="w-[var(--spacing-sidebar)] border-r p-3">
            <Skeleton className="mb-2 h-8 w-full" />
            <Skeleton className="mb-2 h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !data) {
    if (error instanceof ApiError && error.status === 401) return null;
    return <ErrorState error={error} onRetry={() => void refetch()} />;
  }

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <Topbar principal={data} />
      <div className="flex min-h-0 flex-1">
        <Sidebar role={data.role} collapsed={collapsed} onToggle={toggle} />
        <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
