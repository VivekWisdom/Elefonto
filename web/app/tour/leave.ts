import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";
import { goesBack } from "@/lib/tour";

/** Out of the tour, back to where it was started, or to `home` if it was opened by its address. A second press does nothing. */
export function useLeave(home: string) {
  const router = useRouter();
  const left = useRef(false);
  useEffect(() => {
    left.current = false; // also when Next shows the page again that it kept
  }, []);
  return useCallback(() => {
    if (left.current) return;
    left.current = true;
    if (goesBack()) router.back();
    else router.push(home);
  }, [router, home]);
}
