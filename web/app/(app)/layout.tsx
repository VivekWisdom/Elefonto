import { Suspense } from "react";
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
          <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-8 px-6 pt-6 pb-10 wide:max-w-xl wide:pt-8 wide:pb-28">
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
