import { Fresh } from "@/components/fresh";
import { TestingScreen } from "./testing-screen";

export default function TestingPage() {
  return (
    <Fresh>
      <TestingScreen version={process.env.WEB_VERSION ?? ""} />
    </Fresh>
  );
}
