import { Fresh } from "@/components/fresh";
import { FeaturesScreen } from "./features-screen";

export default function FeaturesPage() {
  return (
    <Fresh>
      <FeaturesScreen version={process.env.WEB_VERSION ?? ""} />
    </Fresh>
  );
}
