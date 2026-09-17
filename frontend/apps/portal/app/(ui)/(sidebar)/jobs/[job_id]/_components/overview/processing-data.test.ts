import { describe, expect, it } from "vitest";

import { STAGE_LABEL } from "../../../_components/job-ui";
import { processingStages, registration, sourceCounts, type Scenario } from "./processing-data";

describe("processing preview consistency", () => {
  it.each<Scenario>(["DRAFT", "RUNNING", "FAILED", "CANCELED", "DONE"])(
    "keeps counts and list stages consistent for %s",
    (scenario) => {
      const stages = processingStages(scenario);
      expect(stages.map((stage) => stage.id)).toEqual(Object.keys(STAGE_LABEL));
      for (const stage of stages) {
        const count =
          stage.completed + stage.failed + stage.running + stage.waiting + stage.aborted;
        if (stage.total === null) {
          expect(count).toBe(0);
          expect(stage.status).toBe("DRAFT");
        } else expect(count).toBe(stage.total);
      }
    },
  );
  it("distinguishes unstarted downstream stages from zero completed work", () => {
    const stages = processingStages("RUNNING");
    expect(stages[2]).toMatchObject({ status: "RUNNING", running: 120, waiting: 400 });
    expect(stages.slice(3).every((stage) => stage.total === null)).toBe(true);
  });
  it.each<Scenario>(["FAILED", "CANCELED"])(
    "preserves completed output and accounts for interrupted work in %s",
    (scenario) => {
      expect(processingStages(scenario)[2]).toMatchObject({
        status: scenario,
        completed: 720,
        aborted: 520,
        running: 0,
        waiting: 0,
      });
    },
  );
  it.each<Scenario>(["RUNNING", "FAILED", "CANCELED", "DONE"])(
    "splits ingest failures across sources without losing any for %s",
    (scenario) => {
      const counts = Object.values(sourceCounts(scenario));
      const ingest = processingStages(scenario)[0];
      expect(counts.reduce((sum, item) => sum + item.failed, 0)).toBe(ingest.failed);
      expect(counts.reduce((sum, item) => sum + item.total, 0)).toBe(ingest.total);
      for (const item of counts) expect(item.completed + item.failed).toBe(item.total);
    },
  );
  it("reports zero rather than absence for sources before the job runs", () => {
    const counts = Object.values(sourceCounts("DRAFT"));
    expect(counts).toHaveLength(registration.sources.length);
    expect(counts.every((item) => item.completed === 0 && item.failed === 0)).toBe(true);
  });
  it("reconciles selected source files with final packages and failures", () => {
    const selected = registration.sources.reduce((sum, source) => sum + source.selectedCount, 0);
    const stages = processingStages("DONE");
    expect(selected).toBe(stages[0].total);
    expect(stages[4].completed + stages.reduce((sum, stage) => sum + stage.failed, 0)).toBe(
      selected,
    );
  });
});
