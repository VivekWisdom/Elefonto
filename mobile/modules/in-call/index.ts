import { requireOptionalNativeModule } from "expo";
import type { CallAt } from "../../src/logic/calls.ts";

/** Null on an iPhone, which does this by itself. */
export const inCall = requireOptionalNativeModule<{ at: (where: CallAt) => Promise<void> }>("InCall");
