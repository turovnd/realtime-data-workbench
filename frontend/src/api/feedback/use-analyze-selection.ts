import { useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { getSession } from "../auth";
import { adapter } from "../client";

import { createFeedbackActions } from "./actions";

const actions = createFeedbackActions({
  adapter,
  getSession,
  isOnline: () => navigator.onLine,
});

export const useAnalyzeSelection = () => {
  const client = useQueryClient();
  const workspace = getSession()?.workspace_id;

  const pendingRequest = useRef<{ selection: string; identity: string } | null>(
    null
  );

  const mutation = useMutation({
    mutationFn: actions.analyzeSelection,
    onSuccess: async (_, submission) => {
      if (submission.token !== getSession()?.token) {
        return;
      }

      pendingRequest.current = null;
      await Promise.all([
        client.invalidateQueries({ queryKey: ["feedback", workspace] }),
        client.invalidateQueries({ queryKey: ["feedback-status", workspace] }),
        client.invalidateQueries({ queryKey: ["feedback-record", workspace] }),
        client.invalidateQueries({ queryKey: ["activity", workspace] }),
      ]);
    },
  });

  const analyze = (ids: string[], onSuccess: () => void) => {
    const selection = JSON.stringify([workspace, [...ids].sort()]);
    if (pendingRequest.current?.selection !== selection) {
      pendingRequest.current = { selection, identity: crypto.randomUUID() };
    }
    mutation.mutate(
      {
        ids,
        config: "v2",
        identity: pendingRequest.current.identity,
        token: getSession()?.token,
      },
      { onSuccess }
    );
  };

  return { analyze, pending: mutation.isPending, error: mutation.error };
};
