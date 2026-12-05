//
// Created by YOABC on 11/30/2026.
//
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <stdbool.h>
#include <stdint.h>
typedef unsigned int uint32_t;
#define COLUMN_USERNAME_SIZE 32
#define COLUMN_EMAIL_SIZE 255
#define size_of_attribute(Struct, Attribute) sizeof(((Struct*)0)->Attribute)
#define TABLE_MAX_PAGES 100

typedef struct
{
    uint32_t num_rows;
    void* pages[TABLE_MAX_PAGES];
}Table;

typedef struct
{
    uint32_t id;
    char username[COLUMN_USERNAME_SIZE];
    char email[COLUMN_EMAIL_SIZE];
}Row;
typedef struct
{
    char* buffer;
    size_t buffer_length;
    ssize_t input_length;
}Inputbuffer;

typedef enum
{
    META_COMMAND_SUCCESS,
    META_COMMAND_UNRECOGNIZED_COMMAND
}META_COMMAND_RESULT;

typedef enum
{
    PREPARE_SUCCESS,
    PREPARE_UNRECOGNIZED_STATEMENT,
    PREPARE_SYNTAX_ERROR,
}PrepareResult;

typedef enum
{
    EXECUTE_SUCCESS,
    EXECUTE_TABLE_FULL,
}ExecuteResult;
typedef enum
{
    STATEMENT_INSERT,
    STATEMENT_SELECT,
}StatementType;

typedef struct
{
    StatementType type;
    Row row_to_insert;
}Statement;

const uint32_t ID_SIZE = size_of_attribute(Row, id);
const uint32_t USER_ID_SIZE = size_of_attribute(Row, username);
const uint32_t EMAIL_SIZE = size_of_attribute(Row, email);
const uint32_t ID_OFFSET = 0;
const uint32_t USER_ID_OFFSET = ID_OFFSET + ID_SIZE;
const uint32_t EMAIL_OFFSET = USER_ID_OFFSET + USER_ID_SIZE;
const uint32_t ROW_SIZE = ID_SIZE + USER_ID_SIZE + EMAIL_SIZE;
const uint32_t PAGE_SIZE = 4096;
const uint32_t ROWS_PER_PAGE = PAGE_SIZE / ROW_SIZE;
const uint32_t TABLE_MAX_ROWS = ROWS_PER_PAGE * TABLE_MAX_PAGES;

void serialize_row(Row* row, void* destination)
{
    char* dest = (char*) destination;   
    memcpy(dest + ID_OFFSET, &(row->id), ID_SIZE);
    memcpy(dest + USER_ID_OFFSET, &(row->username), USER_ID_SIZE);
    memcpy(dest + EMAIL_OFFSET, &(row->email), EMAIL_SIZE);
}

void deserialize_row(Row* destination, void *source)
{
    char* src = (char*) source;
    memcpy(&(destination->id), src + ID_OFFSET, ID_SIZE);
    memcpy(&(destination->username), src + USER_ID_OFFSET, USER_ID_SIZE);
    memcpy(&(destination->email), src + EMAIL_OFFSET, EMAIL_SIZE);
}

void print_row(Row* row)
{
    printf("(%d,%s,%s).\n", row->id, row->username, row->email);
}

void* row_slot(Table* table, uint32_t row_num)
{
    uint32_t num = row_num / ROWS_PER_PAGE;
    void* page = table->pages[num];
    if (page == NULL){
        page = table->pages[num] = malloc(PAGE_SIZE);
    }
    uint32_t rowoffset = row_num % ROWS_PER_PAGE;
    uint32_t byteoffset = rowoffset * ROW_SIZE;
    return (char*)page+byteoffset;
}

ExecuteResult execute_insert(Statement* statement, Table* table)
{
    uint32_t rownum = table->num_rows;
    if (rownum > TABLE_MAX_ROWS)
    {
        return EXECUTE_TABLE_FULL;
    }
    Row* row = &(statement->row_to_insert);
    serialize_row(row, row_slot(table, rownum));
    table->num_rows++;
    return EXECUTE_SUCCESS;
}

ExecuteResult execute_select(Statement* statement, Table* table)
{
    Row row;
    uint32_t rownum = table->num_rows;
    for (uint32_t i = 0; i < rownum; i++)
    {
        deserialize_row(&row, row_slot(table, i));
        print_row(&row);
    }
    return EXECUTE_SUCCESS;
}

ExecuteResult execute_statement(Statement* statement, Table* table)
{
    switch (statement->type)
    {
    case(STATEMENT_INSERT):
        return execute_insert(statement, table);
    case(STATEMENT_SELECT):
        return execute_select(statement, table);
    }
}

Table* newtable()
{
    Table* table = (Table*) malloc(sizeof(Table));
    table->num_rows = 0;
    for (uint32_t i = 0; i < TABLE_MAX_PAGES; i++)
    {
        table->pages[i] = NULL;
    }
    return table;
}

void freetable(Table* table)
{
    for (uint32_t i = 0; i < TABLE_MAX_PAGES; i++)
    {
        free(table->pages[i]);
    }
    free(table);
}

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

META_COMMAND_RESULT dometacommand(Inputbuffer* inputbuffer, Table* table)
{
    if (strcmp(inputbuffer->buffer, ".exit") == 0)
    {
        close_inputbuffer(inputbuffer);
        free(table);
        exit(EXIT_SUCCESS);
    }
    else
    {
        return META_COMMAND_UNRECOGNIZED_COMMAND;
    }
}

PrepareResult prepare_statement(Inputbuffer* inputbuffer, Statement* statement)
{
    if (strncmp(inputbuffer->buffer, "INSERT",6) == 0)
    {
        statement->type = STATEMENT_INSERT;
        int args_signed = sscanf(inputbuffer->buffer, "INSERT %u %s %s", &(statement->row_to_insert.id),
            statement->row_to_insert.username, statement->row_to_insert.email );
        if (args_signed < 3)
        {
            return PREPARE_SYNTAX_ERROR;
        }
        return PREPARE_SUCCESS;
    }
    else if (strncmp(inputbuffer->buffer, "SELECT",6) == 0)
    {
        statement->type = STATEMENT_SELECT;
        return PREPARE_SUCCESS;
    }
    else
    {
        return PREPARE_UNRECOGNIZED_STATEMENT;
    }
}

int main(int argc, char *argv[])
{
    Table* table = newtable();
    Inputbuffer* inputbuffer = new_inputbuffer();
    while (true)
    {
        print_prompt();
        read_input(inputbuffer);
        if (inputbuffer->buffer[0] == '.')
        {
            switch (dometacommand(inputbuffer, table))
            {
                case (META_COMMAND_SUCCESS):
                    continue;
                case (META_COMMAND_UNRECOGNIZED_COMMAND):
                    printf("Unrecognized command `%s'\n", inputbuffer->buffer);
                    break;
            }
        }

        Statement statement;
        switch (prepare_statement(inputbuffer, &statement))
        {
        case(PREPARE_SUCCESS):
            break;
        case(PREPARE_UNRECOGNIZED_STATEMENT):
            printf("Unrecognized command `%s'\n", inputbuffer->buffer);
            break;
        case PREPARE_SYNTAX_ERROR:
            printf("This is a syntax error on command `%s'\n", inputbuffer->buffer);
            break;
        }

        switch (execute_statement(&statement,table))
        {
        case(EXECUTE_SUCCESS):
            printf("Executed successfully\n");
            break;
        case(EXECUTE_TABLE_FULL):
            printf("Table is full\n");
            break;

        };
        printf("Executed.\n");

    }
}


