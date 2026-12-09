interface Window {
    tiger_workday: {
        sync: (path: string, progress: HTMLElement) => Promise<string>;
    };
}
(() => {
    "use strict";

    const done_key = "tigerdrive.workday_done";

 function plural(count: number, one: string, many: string): string {
    return `${count} ${count === 1 ? one : many}`;
}
    interface ImportedSchedule {
        schedule: string;
        classes_added: number;
        created: boolean;
    }

    interface SyncResult {
        gpa: number | null;
        completed_credit_hours: number;
        courses_added: number;
        schedule: string;
        classes_added: number;
        schedule_created: boolean;
        schedules?: ImportedSchedule[];
        progress?: {
            overall: {
                required: number;
                satisfying: number;
            } | null;
        } | null;
    }
    // Say in one sentence what a sync saved.
    function summary(data: SyncResult): string {
        const parts = [
            data.gpa === null ? "no GPA yet" : `GPA ${data.gpa.toFixed(2)}`,
            `${data.completed_credit_hours} credit hours`,
            ...(data.progress?.overall?.required
                ? [`${data.progress.overall.satisfying} of ${data.progress.overall.required} degree credit hours satisfying`]
                : []),
            `${plural(data.courses_added, "course", "courses")} added to your profile`,
        ];
        // One schedule per registered term, so spring shows up next to fall.
        const terms = data.schedules?.length ? data.schedules : (data.schedule
            ? [{ schedule: data.schedule, classes_added: data.classes_added, created: data.schedule_created }]
            : []);
        for (const term of terms) {
            const where = term.created ? "the new schedule" : "the schedule";
            parts.push(`${plural(term.classes_added, "class", "classes")} added to ${where} “${term.schedule}”`);
        }
        return `Imported from Workday: ${parts.join(", ")}.`;
    }

    // Run a sync ("sync" or "reset"); resolves to a summary, rejects with a readable message.
        async function sync_workday(path: string, progress: HTMLElement): Promise<string> {
        progress.textContent = "A Chromium window opened — sign in to Workday there. "
            + "This page updates when the sync finishes.";
        progress.focus();

        let response: Response;
        try {
            response = await fetch(`/api/workday/${path}`, {
                method: "POST",
                credentials: "same-origin",
            });
        } catch {
            throw new Error("The app could not be reached. Check that it is still running, then try again.");
        }

        let data: unknown = null;
        try {
            data = await response.json();
        } catch {
            data = null;
        }
        if (!response.ok) {
         const detail = typeof data === "object" && data !== null && "detail" in data && typeof data.detail === "string"? data.detail : "";
            throw new Error(detail || "Workday sync failed. Please try again.");
        }
             if ( typeof data !== "object" || data === null || !("gpa" in data) || (data.gpa !== null && typeof data.gpa !== "number") ) {
                 throw new Error("Invalid GPA in the syn result.");
        }
        return summary(data as SyncResult);
    }

    window.tiger_workday = { sync: sync_workday };

    // ---------- profile page card ----------
    const card = document.querySelector("#workday-card");
    if (!card) {
        return;
    }
        const progressElement = card.querySelector<HTMLElement>("#workday-progress");
    if (!progressElement) {
        return;
    }
    const progress: HTMLElement = progressElement;
    const buttons = [...card.querySelectorAll("button")];

        card.querySelectorAll<HTMLTimeElement>("time[datetime]").forEach((time) => {
        time.textContent = new Date(time.dateTime).toLocaleString();
    });

    // The page reloads after a sync, so the result is carried over in this tab.
    try {
        const note = sessionStorage.getItem(done_key);
        if (note) {
            sessionStorage.removeItem(done_key);
            progress.textContent = note;
            progress.focus();
        }
    } catch {
        // Storage can be blocked; the reloaded page still shows the new data.
    }

    async function run(path: "sync" | "reset"): Promise<void> {
        buttons.forEach((button) => {
            button.disabled = true;
        });
        try {
            const note = await sync_workday(path, progress);
            try {
                sessionStorage.setItem(done_key, note);
            } catch {
                // See above.
            }
            // Reload so the course list in the form shows what was saved.
            window.location.reload();
        } catch (error) {
            progress.textContent = error instanceof Error
                ? error.message
                : "Workday sync invalid. Please try again.";
            buttons.forEach((button) => {
                button.disabled = false;
            });
        }
    }
    
    card.querySelector("#workday-sync")?.addEventListener("click", () => run("sync"));
    
    card.querySelector("#workday-reset")?.addEventListener("click", () => {
        const sure = window.confirm(
            "Replace all your saved courses with the ones in Workday? "
            + "Courses you added or edited by hand will be removed."
        );
        if (sure) {
            run("reset");
        }
    });
})();
