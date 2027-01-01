"use client";

import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { mayBeTalking, REFUSED, staysOpen } from "@/lib/deactivated";
import { useLookAgain } from "@/lib/look-again";
import { Loading } from "./loading";
import { useAskAgain, useMe } from "./screens";

// Hardly anybody ever sees it, so nobody else loads it.
const DeactivatedPage = dynamic(() => import("./deactivated-page").then((found) => found.DeactivatedPage), {
  loading: () => <Loading />,
});

/**
 * Around every page of a space: what an account reads that the owner of the app deactivated, in the
 * place of the page. It opens again by itself once the account is activated.
 */
export function UnlessDeactivated({ children }: { children: React.ReactNode }) {
  const [path, setPath] = useState("");
  const askAgain = useAskAgain();
  const off = useMe()?.deactivated === true;
  const closed = off && path !== "" && !staysOpen(path, window.location.search);
  useLookAgain(askAgain, closed);

  useEffect(() => {
    if (!path || mayBeTalking(path)) return;
    window.addEventListener(REFUSED, askAgain);
    return () => window.removeEventListener(REFUSED, askAgain);
  }, [path, askAgain]);

  return (
    <>
      <Suspense>
        <Path onChange={setPath} />
      </Suspense>
      {closed ? <DeactivatedPage /> : children}
    </>
  );
}

/** Apart, because a page such as a person's has no address yet when it is built. */
function Path({ onChange }: { onChange: (path: string) => void }) {
  const path = usePathname();
  useEffect(() => onChange(path), [path, onChange]);
  return null;
}
