class Reasoner:
    @staticmethod
    def rank_results(results: list) -> list:
        """
        Input: list of dicts from SPARQL query, e.g.
        [{"disease": "http://.../Diabetes", "prob": "0.8"}, ...]
        Returns sorted list of dicts with 'diagnosis' and 'score'.
        """
        if not results:
            return []
        # Look for probability field (commonly 'prob', 'probability', ':has_probability')
        prob_field = None
        for key in results[0].keys():
            if "prob" in key.lower() or "probability" in key.lower():
                prob_field = key
                break
        if prob_field:
            # Convert to float if possible
            for item in results:
                try:
                    item['_score'] = float(item[prob_field])
                except:
                    item['_score'] = 0.0
            sorted_items = sorted(results, key=lambda x: x.get('_score', 0), reverse=True)
            return [{"diagnosis": str(item.get('disease', item.get('d', 'Unknown'))), 
                     "score": item.get('_score', 0)} for item in sorted_items]
        else:
            # No probability, assume each row is a disease, but we might have multiple rows for same disease
            counts = {}
            for item in results:
                disease = str(item.get('disease', item.get('d', 'Unknown')))
                counts[disease] = counts.get(disease, 0) + 1
            sorted_diseases = sorted(counts.items(), key=lambda x: x[1], reverse=True)
            return [{"diagnosis": d, "score": count} for d, count in sorted_diseases]