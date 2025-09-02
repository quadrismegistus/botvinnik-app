// Utility functions for tournament management

export interface TournamentPairing {
  white: string;
  black: string;
}

/**
 * Generate deterministic round-robin tournament pairings from bot IDs
 * Uses a simple hash-based approach to ensure consistent pairing order
 */
export function generateTournamentPairings(botIds: string[]): TournamentPairing[] {
  if (botIds.length < 2) return [];
  
  const pairs: TournamentPairing[] = [];
  
  // Sort bot IDs to ensure deterministic order
  const sortedIds = [...botIds].sort();
  
  for (let i = 0; i < sortedIds.length; i++) {
    for (let j = i + 1; j < sortedIds.length; j++) {
      const a = sortedIds[i];
      const b = sortedIds[j];
      
      // Use simple string comparison to determine colors deterministically
      // This ensures same bots always get same colors in same matchup
      if (a < b) {
        pairs.push({ white: a, black: b });
      } else {
        pairs.push({ white: b, black: a });
      }
    }
  }
  
  return pairs;
}
