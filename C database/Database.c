//
// Created by YOABC on 11/30/2026.
//
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <stdbool.h>
typedef struct
{
    char* buffer;
    size_t buffer_length;
    ssize_t input_length;
}Inputbuffer;
Inputbuffer* new_inputbuffer()
{
    Inputbuffer* inputbuffer = (Inputbuffer*)malloc(sizeof(Inputbuffer));
    inputbuffer->buffer = NULL;
    inputbuffer->buffer_length = 0;
    inputbuffer->input_length = 0;
    return inputbuffer;
}
void print_prompt()
{
    printf("db >");
}
void read_input(Inputbuffer* inputbuffer)
{
    ssize_t bytes_read = getline(&(inputbuffer->buffer), &(inputbuffer->buffer_length), stdin);
    inputbuffer->input_length = bytes_read-1;
    inputbuffer->buffer[bytes_read-1] = 0;
}
void close_inputbuffer(Inputbuffer* inputbuffer)
{
    free(inputbuffer->buffer);
    free(inputbuffer);
}
int main(int argc, char *argv[])
{
    Inputbuffer* inputbuffer = new_inputbuffer();
    while (true)
    {
        print_prompt();
        read_input(inputbuffer);
        if (strcmp(inputbuffer->buffer, "exit") == 0)
        {
            close_inputbuffer(inputbuffer);
            exit(EXIT_SUCCESS);
        }
        else
        {
            printf("Unrecognized command line option '%s'\n", inputbuffer->buffer);
        }
    }
}


