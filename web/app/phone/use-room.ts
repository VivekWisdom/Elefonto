"use client";

import { type Room, RoomEvent } from "livekit-client";
import { useCallback, useEffect, useRef, useState } from "react";
import { type Access, joinCall } from "@/lib/call";
import { haveTalked } from "@/lib/phones";

/**
 * The room in which the user waits for the other phone. `onOver` is told whether the line was lost
 * and whether the two have talked. It isn't called when the page itself goes. Leaving the page leaves the room.
 */
export function useRoom(onOver: (lost: boolean, talked: boolean) => void) {
  const room = useRef<Room | null>(null);
  const over = useRef(onOver);
  const closed = useRef(false);
  const first = useRef<number | null>(null);
  const [there, setThere] = useState(false); // someone on a phone
  const [since, setSince] = useState<number | null>(null); // when they first came in
  const [muted, setMuted] = useState(false);
  const [silent, setSilent] = useState(false); // the browser plays nothing before a press
  useEffect(() => {
    over.current = onOver;
  });

  const leave = useCallback(() => {
    const left = room.current;
    room.current = null;
    setThere(false);
    void left?.disconnect();
  }, []);
  useEffect(() => {
    closed.current = false;
    return () => {
      closed.current = true;
      leave();
    };
  }, [leave]);

  /** `again`: back into the same call, so the clock runs on. */
  const enter = useCallback(async (access: Access, again = false) => {
    let gone = false;
    let mine: Room | null = null;
    setMuted(false);
    if (!again) {
      first.current = null;
      setSince(null);
    }
    mine = await joinCall(access, {
      onOther: (present) => {
        setThere(present);
        if (present) setSince((first.current ??= Date.now()));
      },
      onEnd: (lost) => {
        gone = true;
        setThere(false);
        if (!mine || room.current !== mine) return; // the user hung up, or went to another page
        room.current = null;
        over.current(lost, haveTalked(first.current));
      },
    });
    if (gone) throw new Error("the room closed at once");
    if (closed.current) {
      // The page went while it was still coming in. Nobody may stay in a call they can't see.
      void mine.disconnect();
      throw new Error("the page has gone");
    }
    room.current = mine;
    // Back after the page was loaded again, nothing was pressed yet, and some browsers want that.
    const joined = mine;
    joined.on(RoomEvent.AudioPlaybackStatusChanged, () => setSilent(!joined.canPlaybackAudio));
    setSilent(!joined.canPlaybackAudio);
  }, []);
  const listen = useCallback(() => void room.current?.startAudio(), []);

  const mute = useCallback(async (off: boolean) => {
    await room.current?.localParticipant.setMicrophoneEnabled(!off);
    setMuted(off);
  }, []);

  return { enter, leave, mute, muted, listen, silent, there, since };
}
