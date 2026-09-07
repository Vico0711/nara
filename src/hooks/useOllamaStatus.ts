import { useEffect, useState } from "react";
import { fetchOllamaStatus } from "../services/naraCore";

export type OllamaConnectionState =
    | "checking"
    | "ready"
    | "missing-model"
    | "offline";

const CHECK_INTERVAL_MS = 10_000;
const REQUEST_TIMEOUT_MS = 3_000;

export function useOllamaStatus(
    coreConnected: boolean,
    ): OllamaConnectionState {
    const [state, setState] =
        useState<OllamaConnectionState>("checking");

    useEffect(() => {
        if (!coreConnected) {
        setState("offline");
        return;
        }

        let stopped = false;
        let requestInProgress = false;
        let activeController: AbortController | null = null;

        async function checkOllama() {
        if (requestInProgress) {
            return;
        }

        requestInProgress = true;
        const controller = new AbortController();
        activeController = controller;

        const timeoutId = window.setTimeout(() => {
            controller.abort();
        }, REQUEST_TIMEOUT_MS);

        try {
            const status = await fetchOllamaStatus(controller.signal);

            if (!stopped) {
            if (!status.online) {
                setState("offline");
            } else if (!status.model_available) {
                setState("missing-model");
            } else {
                setState("ready");
            }
            }
        } catch {
            if (!stopped) {
            setState("offline");
            }
        } finally {
            window.clearTimeout(timeoutId);
            requestInProgress = false;
            activeController = null;
        }
        }

        void checkOllama();

        const intervalId = window.setInterval(() => {
        void checkOllama();
        }, CHECK_INTERVAL_MS);

        return () => {
        stopped = true;
        activeController?.abort();
        window.clearInterval(intervalId);
        };
    }, [coreConnected]);

    return state;
}