import { Suspense } from "react";
import { page } from "@/components/columns";
import { Deactivated } from "@/components/deactivated";
import { ElephantPanel } from "@/components/elephant-panel";
import { IncomingCall } from "@/components/incoming-call";
import { Nav } from "@/components/nav";
import { Screens } from "@/components/screens";
import { WidePages } from "@/components/wide";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Screens>
      <IncomingCall />
      <WidePages>
        <div data-wide className="flex flex-1 flex-col wide:flex-row">
          <main className={`${page} flex flex-1 flex-col gap-8 pb-10 wide:pb-36`}>
            <Deactivated />
            {children}
          </main>
          <Suspense>
            <Nav>
              <ElephantPanel />
            </Nav>
          </Suspense>
        </div>
      </WidePages>
    </Screens>
  );
}
