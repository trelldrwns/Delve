// Phase 0 prototype data for the search surface. Replaced by /api/search in phase 5.

export type Source = 'OpenAlex' | 'arXiv' | 'S2' | 'RSS' | 'Member-added'
export type Paper = {
  id: string
  title: string
  authors: string
  venue: string
  year: number
  sources: Source[]
  savedBy?: number
}
export type Person = { id: string; name: string; school: string; reason: string }
export type Post = { id: string; author: string; handle: string; body: string; replies: number }
export type Results = { papers: Paper[]; library: Paper[]; people: Person[]; posts: Post[] }

const papers: Paper[] = [
  {
    id: 'p1',
    title: 'Attention is all you need',
    authors: 'Vaswani, Shazeer, Parmar, et al.',
    venue: 'NeurIPS',
    year: 2017,
    sources: ['OpenAlex', 'arXiv', 'S2'],
  },
  {
    id: 'p2',
    title: 'Retrieval-augmented generation for knowledge-intensive NLP tasks',
    authors: 'Lewis, Perez, Piktus, et al.',
    venue: 'NeurIPS',
    year: 2020,
    sources: ['OpenAlex', 'arXiv'],
  },
  {
    id: 'p3',
    title: 'Mining of massive datasets: locality-sensitive hashing revisited',
    authors: 'Leskovec, Rajaraman, Ullman',
    venue: 'Cambridge UP',
    year: 2020,
    sources: ['OpenAlex'],
  },
  {
    id: 'p4',
    title: 'Governing artificial intelligence: a policy evaluation framework for India',
    authors: 'Rao, Iyer',
    venue: 'Policy & Internet',
    year: 2025,
    sources: ['OpenAlex', 'S2'],
  },
  {
    id: 'p5',
    title: 'Single-cell transcriptomics with graph neural networks',
    authors: 'Chen, Menon, Gupta',
    venue: 'Bioinformatics',
    year: 2024,
    sources: ['arXiv'],
  },
]

const library: Paper[] = [
  { ...papers[1], savedBy: 14 },
  { ...papers[0], savedBy: 11 },
  {
    id: 'l3',
    title: 'The anatomy of a large-scale hypertextual web search engine',
    authors: 'Brin, Page',
    venue: 'WWW',
    year: 1998,
    sources: ['OpenAlex', 'Member-added'],
    savedBy: 6,
  },
  { ...papers[3], savedBy: 4 },
]

const people: Person[] = [
  {
    id: 'u1',
    name: 'Ananya Rao',
    school: 'School of Law, Governance and Public Policy',
    reason: 'Works on AI governance',
  },
  {
    id: 'u2',
    name: 'Vikram Menon',
    school: 'School of Biosciences',
    reason: 'Also works on bioinformatics',
  },
  {
    id: 'u3',
    name: 'Priya Iyer',
    school: 'School of Engineering',
    reason: 'Works on NLP and data mining',
  },
  {
    id: 'u4',
    name: 'Rahul Deshpande',
    school: 'School of Natural Sciences and Mathematics',
    reason: 'Works on graph theory',
  },
]

const posts: Post[] = [
  {
    id: 'q1',
    author: 'Priya Iyer',
    handle: 'priya',
    body: 'Has anyone compared BM25 against dense retrieval on Indian-language corpora? Looking for a reading list.',
    replies: 7,
  },
  {
    id: 'q2',
    author: 'Ananya Rao',
    handle: 'ananya',
    body: 'Draft notes on how the DPDP Act affects research data sharing across schools. Feedback welcome.',
    replies: 12,
  },
  {
    id: 'q3',
    author: 'Vikram Menon',
    handle: 'vikram',
    body: 'Sharing a paper on GNNs for single-cell data. The evaluation section is worth a read.',
    replies: 3,
  },
]

export const recentSearches = ['retrieval augmented generation', 'pagerank', 'data protection law']
export const trendingTopics = [
  { name: 'AI governance', spiking: true },
  { name: 'Bioinformatics', spiking: false },
  { name: 'Climate policy', spiking: true },
  { name: 'Graph theory', spiking: false },
  { name: 'NLP', spiking: false },
]
export const tryAsking = [
  'What are the main approaches to retrieval-augmented generation?',
  'How is PageRank used beyond web search?',
  'What does Indian data protection law say about research data?',
]

function matches(text: string, words: string[]) {
  const t = text.toLowerCase()
  return words.some((w) => t.includes(w))
}

export function fakeSearch(q: string): Results {
  const words = q
    .toLowerCase()
    .split(/\s+/)
    .filter((w) => w.length > 1)
  const hit = <T extends object>(items: T[]) => {
    const found = items.filter((i) => matches(Object.values(i).join(' '), words))
    // prototype: unknown words still show sample results, except the "zzz" empty-state probe
    return found.length || q.toLowerCase().startsWith('zzz') ? found : items
  }
  return { papers: hit(papers), library: hit(library), people: hit(people), posts: hit(posts) }
}
