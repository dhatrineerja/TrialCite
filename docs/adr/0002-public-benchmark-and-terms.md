# 0002: Public benchmark and its terms

- Date: 18 Dec 2026
- Status: accepted (18 Dec 2026)
- Context: Goal G4 needs a public benchmark so others can compare results. It must be freely downloadable and its terms must allow use in a public repository and write-up.
- Options considered:
  1. **TREC Clinical Trials track 2021 and 2022.** 125 synthetic patient topics with graded judgements (eligible, excluded, not relevant) over an April 27, 2021 ClinicalTrials.gov snapshot. Also used in the TrialGPT paper, so published numbers exist on the same split. Large corpus (~375k trials, ~1.7 GB) needs an offline index.
  2. **TREC Precision Medicine 2017-2019 (clinical trials subtask).** Older, fewer topics, and its topics are structured (disease, gene, demographics) rather than free-text patients, so it tests less of what TrialCite does.
  3. **Own set only.** No outside comparison; fails G4.
- Decision: **TREC Clinical Trials 2021 (dev) and 2022 (held-out test)**, used offline only. The index design and split are set in ADR-0010.

## Access (checked 18 Dec 2026)

trec-cds.org/2022.html links the five corpus zips (`ClinicalTrials.2021-04-27.part1.zip` … `part5.zip`, 282-365 MB each) and `topics2022.xml` directly. The page mentions no registration, login or data-use agreement for downloading. The only sign-up it mentions is for taking part in the 2022 track, which is over. The judgement files come from NIST (checksums in [DATA.md, Section 4](../DATA.md#4-trec-clinical-trials-benchmark-)).

## Terms

**Topics and judgements: NIST licence.** Source: https://www.nist.gov/open/license, "Copyright, Fair Use, and Licensing Statements for SRD, Data, Software, and Technical Series Publications" (page shows "Created May 27, 2015, Updated November 5, 2026"). The section that applies is "Fair Use of Other NIST Data/Works". Copied in full by the owner from the live page on 18 Dec 2026:

> Data/works created by NIST employees that are not covered by the Standard Reference Data Act are subject to 17 U.S.C. §105 and generally are not subject to copyright protection within the United States.  NIST data or other works may be subject to copyright protection in foreign countries.  NIST may also obtain and hold copyright in data/works created by non-NIST employees (e.g., NIST contractors) when copyright is assigned to NIST.  Distributions of non-SRD products should include the following statement:
>
> This data/work was created by employees of the National Institute of Standards and Technology (NIST), an agency of the Federal Government. Pursuant to title 17 United States Code Section 105, works of NIST employees are not subject to copyright protection in the United States.  This data/work may be subject to foreign copyright.
>
> The data/work is provided by NIST as a public service and is expressly provided “AS IS.” NIST MAKES NO WARRANTY OF ANY KIND, EXPRESS, IMPLIED OR STATUTORY, INCLUDING, WITHOUT LIMITATION, THE IMPLIED WARRANTY OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, NON-INFRINGEMENT AND DATA ACCURACY. NIST does not warrant or make any representations regarding the use of the data or the results thereof, including but not limited to the correctness, accuracy, reliability or usefulness of the data. NIST SHALL NOT BE LIABLE AND YOU HEREBY RELEASE NIST FROM LIABILITY FOR ANY INDIRECT, CONSEQUENTIAL, SPECIAL, OR INCIDENTAL DAMAGES (INCLUDING DAMAGES FOR LOSS OF BUSINESS PROFITS, BUSINESS INTERRUPTION, LOSS OF BUSINESS INFORMATION, AND THE LIKE), WHETHER ARISING IN TORT, CONTRACT, OR OTHERWISE, ARISING FROM OR RELATING TO THE DATA (OR THE USE OF OR INABILITY TO USE THIS DATA), EVEN IF NIST HAS BEEN ADVISED OF THE POSSIBILITY OF SUCH DAMAGES.
>
> To the extent that NIST may hold copyright in countries other than the United States, you are hereby granted the non-exclusive irrevocable and unconditional right to print, publish, prepare derivative works and distribute the NIST data, in any medium, or authorize others to do so on your behalf, on a royalty-free basis throughout the world.
>
> You may improve, modify, and create derivative works of the data or any portion of the data, and you may copy and distribute such modifications or works. Modified works should carry a notice stating that you changed the data and should note the date and nature of any such change. Please explicitly acknowledge the National Institute of Standards and Technology as the source of the data:  Data citation recommendations are provided at https://www.nist.gov/open/license.
>
> Permission to use this data is contingent upon your acceptance of the terms of this agreement and upon your providing appropriate acknowledgments of NIST’s creation of the data/work.

**Corpus (trial text): ClinicalTrials.gov terms.** Full verbatim clauses are in [DATA.md, Section 1](../DATA.md#1-clinicaltrialsgov-terms-) (copied 17 Dec 2026; terms last updated January 31, 2023). The key points for a 2021 snapshot: name ClinicalTrials.gov as the source, keep published data current, show the processing date, and state modifications.

## How TrialCite complies

| Requirement | What we do |
|---|---|
| Name NIST as source | README, EVAL_REPORT and write-up credit NIST and cite the TREC overview papers (Roberts et al.) |
| Accept the terms ("Permission to use this data is contingent upon…") | Recorded here; the NIST acknowledgement above is the condition we meet |
| Include NIST's statement when distributing | If the repo ever ships NIST files or converted topics, the folder includes NIST's statement (quoted above) in a `NOTICE.md`. The plan is to download them in scripts instead, so nothing NIST-made is committed |
| Note changes to topics | Topics are converted to TrialCite's patient-input format; the converter is in the repo, the original text is kept, and the report states the change and its date |
| Keep ClinicalTrials.gov data current | The 2021 snapshot is **never published or shown in the app**, and never committed. Scripts download it from the source |
| No warranty | Results are described as benchmark results, not clinical validation |

- Evidence: [PLAN.md, Stage 3b benchmark facts](../PLAN.md#benchmark-facts-checked-17-dec-2026); [DATA.md, Section 4](../DATA.md#4-trec-clinical-trials-benchmark-).
- Consequences: Needs an offline benchmark index (local Docker Postgres or Kaggle), not Neon. Benchmark LLM calls don't fit Groq's free plan at scale (DATA.md, Section 6), so Stage 3 must cache calls and budget them. Comparison with TrialGPT uses its published numbers on the same split only.
