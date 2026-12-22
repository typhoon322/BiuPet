#pragma once

typedef enum {
    MD_TEXT = 0,
    MD_BOLD = 1,
    MD_CODE = 2,
    MD_HEADING = 3,
} md_style_t;

typedef struct {
    char text[160];
    md_style_t style;
} md_span_t;

int markdown_parse(const char *src, md_span_t *out, int max);
