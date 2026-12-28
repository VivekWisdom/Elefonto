import { Fresh } from "@/components/fresh";
import { AdminScreen } from "../admin/admin-screen";

/** The admin page, with the counts open. The notification that something broke opens this one. */
export default function NumbersPage() {
  return (
    <Fresh>
      <AdminScreen counts />
    </Fresh>
  );
}
