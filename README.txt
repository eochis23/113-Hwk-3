I used the gemini API to call gemini to play chess against a locally installed 
chess AI. The AI is prompted to return the moves in standard chess 
notation as text e.g. "Rxc5", "d6", "O-O". This is interesting because AI likes 
to hallucinate chess moves. So, in addition to getting the moves from the API, 
the game must also choose which piece the AI "thinks" that it is moving if the 
move is not valid or, sometimes it must create a new piece to make the move. 

My code requires a Gemini API key which can be downloaded here:
https://aistudio.google.com/app/api-keys
Store this in a file called key.txt in the same folder as your Python file.

It also requires a local instance of stockfish which can be downloaded here:
https://stockfishchess.org/download/
Put the compiled binary in the same folder as the Python code and ensure the 
name is just "stockfish". Or, change the STOCKFISH_PATH variable in the code.


I used Gemini 3 pro with the following prompt strategy:
I first asked the AI to create a chess app where black was controlled by the 
user and white by text inputs through a function. After some wrestling with
sprites I got that working. Then I had it control the white pieces with Gemini 
and crash when an illegal move was made. Then I described what it should do when
an illegal move was made. After testing it myself I tried to integrate my local 
copy of stockfish. It could not handle this for some reason and kept introducing
glitches so I then had to start a new session and write a prompt that told it 5 
times to not change the white player or visuals at all. Then it finally worked. 
In between all of these major steps I also spent a lot of time getting it to fix
minor details and not delete things... 

