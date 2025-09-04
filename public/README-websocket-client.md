# Botvinnik WebSocket Analysis Client

A simple HTML client for testing the async WebSocket chess analysis server.

## Features

- **Real-time Analysis**: Connect to the WebSocket server for live chess position analysis
- **FEN Input**: Enter any chess position in FEN notation
- **Progress Tracking**: See analysis progress in real-time as the engine searches deeper
- **Move Evaluation**: View top moves with scores, win chances, and evaluation details
- **Preset Positions**: Quick access to common opening positions
- **Cancel Analysis**: Stop analysis at any time
- **Connection Status**: Visual indicator of WebSocket connection state

## Usage

1. **Start the WebSocket Server**:
   ```bash
   cd src-tauri/resources/python
   python engine_server.py
   ```

2. **Open the Client**:
   Open `public/websocket-client.html` in your web browser

3. **Enter FEN Position**:
   - Type or paste a FEN string in the input field
   - Or click one of the preset position buttons
   - Set the desired analysis depth (default: 15)

4. **Start Analysis**:
   - Click "Analyze Position" to begin
   - Watch real-time progress updates in the results area
   - The analysis shows top moves with their evaluations

5. **Cancel if Needed**:
   - Click "Cancel Analysis" to stop the current analysis

## Message Types

The client displays different types of messages:

- **🟦 Progress**: Real-time updates during analysis showing depth and top moves
- **🟩 Done**: Analysis completed successfully
- **🟥 Error**: Analysis errors or connection issues
- **🟨 System**: Connection status and client actions

## Example FEN Positions

- **Starting Position**: `rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1`
- **King's Pawn Opening**: `rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1`
- **Queen's Gambit**: `rnbqkbnr/ppp2ppp/3p4/4p3/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 1`

## WebSocket Protocol

The client communicates with the server using JSON messages:

**Client → Server:**
```json
{"type": "analyze", "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "maxDepth": 15}
{"type": "cancel"}
```

**Server → Client:**
```json
{"type": "progress", "fen": "...", "depth": 10, "progress": 67, "lines": [...]}
{"type": "done", "fen": "..."}
{"type": "error", "error": "message"}
```

## Browser Support

Requires a modern browser with WebSocket support:
- Chrome 16+
- Firefox 11+
- Safari 6+
- Edge 12+

## Troubleshooting

- **Connection Failed**: Make sure the WebSocket server is running on port 8756
- **No Analysis Results**: Check that Stockfish binary is properly configured
- **Slow Analysis**: Increase depth for more thorough analysis, or decrease for faster results
