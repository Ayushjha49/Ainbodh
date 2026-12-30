// The example chips on the start screen, one set per law.
// Each chip shows a short label and asks the full question. The questions are development-set
// questions in their original wording (never from the blind set), each checked to retrieve its
// section under the law it is shown for.

import type { ActFilterId } from "./api.ts";

export interface ExampleChip {
  label: string;
  question: string;
}

const LABOUR_CHIPS: ExampleChip[] = [
  { label: "Equal pay for women?", question: "Can my employer pay a woman less than a man for the same job?" },
  { label: "Overtime pay rate", question: "How much extra pay do I get for overtime?" },
  { label: "Notice to end a job", question: "How much notice is needed before ending a job of more than one year?" },
  { label: "Casual worker: when paid?", question: "I worked as a casual labourer for one day. When must I be paid?" },
];

export const EXAMPLE_CHIPS: Record<ActFilterId, ExampleChip[]> = {
  labour: LABOUR_CHIPS,
  // "Both laws" uses the Labour set: under this filter the 15-year-old question misses both
  // Section 5 and Article 39 in search
  all: LABOUR_CHIPS,
  constitution: [
    { label: "Free school to grade 10?", question: "Do I have to pay school fees for my child at a government school up to grade 10?" },
    { label: "Caste discrimination?", question: "A tea shop owner refused to serve me because of my caste. Is that against the law?" },
    { label: "Time limit after arrest", question: "How soon must the police take someone they arrested in front of a judge?" },
    { label: "Can a 15-year-old work?", question: "Can a 15-year-old be made to work in a factory?" },
  ],
};
