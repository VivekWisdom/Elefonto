import Link from "next/link";
import { Avatar } from "@/components/avatar";
import { useWords } from "@/components/screens";
import type { Person } from "@/lib/people";

const item =
  "flex w-full flex-col items-center gap-1 rounded-2xl p-1 text-center text-lg focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground";

/**
 * Everyone in the group, in one line that slides, after the way to change who that is. An item is a little over a quarter of the line, so
 * the fourth is cut at the edge and shows that there is more.
 */
export function MembersLine({ people, onEdit }: { people: Person[]; onEdit: () => void }) {
  const t = useWords().circles;
  return (
    <ul
      aria-label={t.whoFamily}
      className="-mx-6 flex snap-x scroll-px-6 gap-2 overflow-x-auto px-6 [scrollbar-width:none] wide:mx-0 wide:flex-wrap wide:gap-y-4 wide:overflow-visible wide:px-0"
    >
      <li className="w-[27%] shrink-0 snap-start">
        <button type="button" onClick={onEdit} className={item}>
          <span
            aria-hidden
            className="flex size-13 items-center justify-center rounded-full border-2 border-dashed border-foreground/40"
          >
            <svg viewBox="0 0 24 24" className="size-6 fill-none stroke-current stroke-2">
              <path d="M4 20h4L19 9l-4-4L4 16v4Zm9-13 4 4" strokeLinejoin="round" />
            </svg>
          </span>
          <span className="w-full leading-tight wrap-break-word text-muted">{t.editPeople}</span>
        </button>
      </li>
      {people.map(({ id, name }) => (
        <li key={id} className="w-[27%] shrink-0 snap-start">
          <Link href={`/people/${id}`} className={item}>
            <Avatar id={id} name={name} />
            <span className="w-full truncate">{name}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
