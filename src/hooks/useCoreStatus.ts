import { useEffect, useState } from "react";
import { fetchCoreHealth } from "../services/naraCore";

export type CoreConnectionState = "checking" | "online" | "offline";

const CHECK_INTERVAL_MS = 5_000;
const REQUEST_TIMEOUT_MS = 2_500;

export function useCoreStatus(): CoreConnectionState {
    const [state, setState] = useState<CoreConnectionState>("checking");

    useEffect(() => {
        let stopped = false;
        let requestInProgress = false;
        let activeController: AbortController | null = null;

        async function checkCore() {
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
            await fetchCoreHealth(controller.signal);

            if (!stopped) {
            setState("online");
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

        void checkCore();

        const intervalId = window.setInterval(() => {
        void checkCore();
        }, CHECK_INTERVAL_MS);

        return () => {
        stopped = true;
        activeController?.abort();
        window.clearInterval(intervalId);
        };
    }, []);

    return state;
}