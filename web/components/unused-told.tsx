"use client";

import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import type { Me } from "@/lib/people";
import { useWords } from "./screens";

const PATH = "/api/unused";

/**
 * A space that nobody opens for three months is deleted, and that counts only from the day on which this was
 * read here. So it is said once, on Today or in setup. In Settings it always stands, see `keep-space.tsx`.
 */
export function UnusedTold({ me }: { me: Me }) {
  return me.ends_unused ? <Once /> : null;
}

function Once() {
  const words = useWords();
  const { data } = useLoad<{ told: boolean }>(PATH);
  const [shown, setShown] = useState(false);
  const isNew = data?.told === false;

  useEffect(() => {
    if (!isNew) return;
    let here = true;
    api(PATH, { method: "POST" }).then(
      () => here && setShown(true),
      () => null, // then nothing counts yet, and it is said the next time
    );
    return () => {
      here = false;
    };
  }, [isNew]);

  // It stays while this page is open, also once the server says that they were told.
  return isNew || shown ? <p className="text-xl">{words.unused.told}</p> : null;
}
