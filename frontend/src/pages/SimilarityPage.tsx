import { SimilaritySearch } from '../components/research/SimilaritySearch';

export function SimilarityPage() {
  return (
    <div>
      <div className="mb-6">
        <h1 className="text-xl font-semibold text-gray-900">Similarity Search</h1>
        <p className="text-sm text-gray-500 mt-1">
          Search your molecule library by structural similarity using Morgan-2 fingerprints and Tanimoto coefficient.
        </p>
      </div>
      <SimilaritySearch />
    </div>
  );
}
