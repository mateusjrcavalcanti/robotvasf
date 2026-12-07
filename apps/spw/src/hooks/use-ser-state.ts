import { useSyncExternalStore } from "react";
import type { SerClient } from "../lib/ser-client";
import { EMPTY_SER_STATE } from "../lib/ser-state";
const emptySnapshot = () => EMPTY_SER_STATE;
const noSubscription = () => () => {};
export function useSerState(client: SerClient | null) {
  return useSyncExternalStore(client?.state.subscribe ?? noSubscription, client?.state.getSnapshot ?? emptySnapshot, emptySnapshot);
}
