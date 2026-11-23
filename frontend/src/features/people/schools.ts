/** The six schools (MAIN_PROMPT §0); slugs match config/schools_topics.yaml. */
export const SCHOOLS = [
  { slug: 'engineering', name: 'School of Engineering', short: 'Engineering' },
  { slug: 'management', name: 'School of Management Sciences', short: 'Management Sciences' },
  {
    slug: 'law',
    name: 'School of Law, Governance and Public Policy',
    short: 'Law, Governance and Public Policy',
  },
  { slug: 'biosciences', name: 'School of Biosciences', short: 'Biosciences' },
  {
    slug: 'natural-sciences',
    name: 'School of Natural Sciences and Mathematics',
    short: 'Natural Sciences and Mathematics',
  },
  {
    slug: 'arts',
    name: 'School of Arts, Humanities and Social Sciences',
    short: 'Arts, Humanities and Social Sciences',
  },
] as const
