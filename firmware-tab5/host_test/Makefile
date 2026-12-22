CC ?= clang
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -I../main
CJSON_DIR ?= $(HOME)/esp/esp-idf/components/json/cJSON
SRC = test_session_store.c ../main/session_store.c ../main/mock_session_source.c ../main/live_session_source.c ../main/live_session_apply.c $(CJSON_DIR)/cJSON.c
CFLAGS += -I$(CJSON_DIR)

.PHONY: test clean
test: test_session_store test_markdown
	./test_session_store
	./test_markdown

test_session_store: $(SRC) ../main/session_store.h ../main/session_types.h ../main/mock_session_source.h ../main/live_session_source.h ../main/live_session_apply.h
	$(CC) $(CFLAGS) -o $@ $(SRC)

test_markdown: test_markdown.c ../main/markdown.c ../main/markdown.h
	$(CC) $(CFLAGS) -o $@ test_markdown.c ../main/markdown.c

clean:
	rm -f test_session_store test_markdown