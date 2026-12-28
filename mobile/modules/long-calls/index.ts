import { requireOptionalNativeModule } from "expo";
import type { Allowed } from "../../src/logic/long-calls.ts";

type LongCalls = {
  look: () => Promise<Allowed>;
  start: (site: string, key: string, words: Record<string, string>) => Promise<void>;
  stop: () => Promise<void>;
  allowCalls: () => Promise<void>;
  allowWhatsApp: () => Promise<void>;
  openAppSettings: () => Promise<void>;
};

/** Null on an iPhone, and in an app from before there was this module. */
export const longCalls = requireOptionalNativeModule<LongCalls>("LongCalls");
