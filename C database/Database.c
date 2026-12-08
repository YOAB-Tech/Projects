//
// Created by YOABC on 11/30/2026.
//
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <stdbool.h>
#include <inttypes.h>
#include <stdint.h>
#define COLUMN_USERNAME_SIZE 32
#define COLUMN_EMAIL_SIZE 255
#define size_of_attribute(Struct, Attribute) sizeof(((Struct*)0)->Attribute)
#define TABLE_MAX_PAGES 100

typedef struct
{
    int file_descriptor;
    off_t file_length;
    char* pages[TABLE_MAX_PAGES];
}Pager;
typedef struct
{
    uint32_t num_rows;
    Pager* pager;
}Table;


typedef struct
{
    uint32_t id;
    char username[COLUMN_USERNAME_SIZE+1];
    char email[COLUMN_EMAIL_SIZE+1];
}Row;
typedef struct
{
    char* buffer;
    size_t buffer_length;
    size_t input_length;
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
    PREPARE_STRING_TOO_LONG,
    PREPARE_NEGATIVE_ID,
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
    printf("(%" PRIu32 ",%s,%s).\n", row->id, row->username, row->email);
}

void* get_page(Pager* pager, uint32_t num)
{
    if (num >= TABLE_MAX_PAGES)
    {
        printf("Page number out of bounds\n");
        exit(EXIT_FAILURE);
    }

    if (pager->pages[num] == NULL)
    {
        char* page = (char*)calloc(PAGE_SIZE, sizeof(char));
        if (page == NULL)
        {
            printf("Unable to allocate page %" PRIu32 "\n", num);
            exit(EXIT_FAILURE);
        }

        uint32_t num_pages = pager->file_length / PAGE_SIZE;
        if (pager->file_length % PAGE_SIZE)
        {
            num_pages++;
        }

        if (num < num_pages)
        {
            off_t offset = lseek(pager->file_descriptor, (off_t)num * PAGE_SIZE, SEEK_SET);
            if (offset < 0)
            {
                printf("Unable to seek to page %" PRIu32 ": %s\n", num, strerror(errno));
                free(page);
                exit(EXIT_FAILURE);
            }

            ssize_t bytes_read = read(pager->file_descriptor, page, PAGE_SIZE );
            if (bytes_read < 0)
            {
                printf("Error reading file: %s\n", strerror(errno));
                free(page);
                exit(EXIT_FAILURE);
            }
        }
        pager->pages[num] = page;
    }
    return pager->pages[num];

}

void* row_slot(Table* table, uint32_t row_num)
{
    uint32_t num = row_num / ROWS_PER_PAGE;
    void* page = get_page(table->pager, num);
    uint32_t rowoffset = row_num % ROWS_PER_PAGE;
    uint32_t byteoffset = rowoffset * ROW_SIZE;
    return (char*)page+byteoffset;
}

ExecuteResult execute_insert(Statement* statement, Table* table)
{
    uint32_t rownum = table->num_rows;
    if (rownum >= TABLE_MAX_ROWS)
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
    (void)statement;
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

    printf("Unknown statement type\n");
    exit(EXIT_FAILURE);
}

Pager* pager_open(const char* filename)
{
    int fd = open(filename, O_RDWR | O_CREAT, S_IWUSR | S_IRUSR);
    if (fd < 0)
    {
        printf("Unable to open file %s: %s\n", filename, strerror(errno));
        exit(EXIT_FAILURE);
    }

    off_t filelength = lseek(fd, 0 , SEEK_END);
    if (filelength < 0)
    {
        printf("Unable to determine file length: %s\n", strerror(errno));
        close(fd);
        exit(EXIT_FAILURE);
    }

    Pager* pager = (Pager*)malloc(sizeof(*pager));
    if (pager == NULL)
    {
        printf("Unable to allocate pager\n");
        close(fd);
        exit(EXIT_FAILURE);
    }

    pager->file_descriptor = fd;
    pager->file_length = filelength;
    for (uint32_t i = 0; i < TABLE_MAX_PAGES; i++)
    {
        pager->pages[i] = NULL;
    }
    return pager;
}
Table* db_open(const char* filename)
{
    Pager* pager = pager_open(filename);
    uint32_t full_pages = pager->file_length / PAGE_SIZE;
    uint32_t remaining_bytes = pager->file_length % PAGE_SIZE;
    uint32_t num_rows =
        full_pages * ROWS_PER_PAGE + remaining_bytes / ROW_SIZE;

    Table* table = (Table*)malloc(sizeof(*table));
    if (table == NULL)
    {
        printf("Unable to allocate table\n");
        close(pager->file_descriptor);
        free(pager);
        exit(EXIT_FAILURE);
    }

    table->num_rows = num_rows;
    table->pager = pager;
    return table;
}

void pager_flush(Pager* pager, uint32_t page_num, uint32_t bytes)
{
    if (pager->pages[page_num] == NULL)
    {
        printf("you cant flush a null page \n");
        exit(EXIT_FAILURE);
    }
    off_t offset = lseek(pager->file_descriptor, page_num * PAGE_SIZE, SEEK_SET);
    if (offset < 0)
    {
        printf("Unable to seek to page %" PRIu32 ": %s\n", page_num, strerror(errno));
        exit(EXIT_FAILURE);
    }

    char* data = pager->pages[page_num];
    size_t remaining = bytes;
    while (remaining > 0)
    {
        ssize_t bytes_written = write(pager->file_descriptor, data, remaining);
        if (bytes_written < 0)
        {
            if (errno == EINTR)
            {
                continue;
            }
            printf("Error writing to page %" PRIu32 ": %s\n",
                   page_num, strerror(errno));
            exit(EXIT_FAILURE);
        }
        if (bytes_written == 0)
        {
            printf("Unable to make progress writing page %" PRIu32 "\n", page_num);
            exit(EXIT_FAILURE);
        }
        data += bytes_written;
        remaining -= (size_t)bytes_written;
    }
}

void db_close(Table* table)
{
    Pager* pager = table->pager;
    uint32_t num_pages = table->num_rows / ROWS_PER_PAGE;
    for (uint32_t i = 0; i < num_pages; i++)
    {
        if (pager->pages[i] != NULL)
        {
            pager_flush(pager, i , PAGE_SIZE);
            free(pager->pages[i]);
            pager->pages[i] = NULL;
        }
    }
    uint32_t remained_rows = table->num_rows % ROWS_PER_PAGE;
    int fd = pager->file_descriptor;
    if (remained_rows > 0)
    {
        pager_flush(pager,num_pages, remained_rows * ROW_SIZE);
        free(pager->pages[num_pages]);
        pager->pages[num_pages] = NULL;
    }
    int result = close(fd);
    if (result == -1)
    {
        printf("Error closing file\n");
        exit(EXIT_FAILURE);
    }
    for (uint32_t i = 0; i < TABLE_MAX_PAGES; i++)
    {
        if (pager->pages[i] != NULL)
        {
            free(pager->pages[i]);
            pager->pages[i] = NULL;
        }
    }
    free(pager);
    free(table);
}

Inputbuffer* new_inputbuffer()
{
    Inputbuffer* inputbuffer =(Inputbuffer*)malloc(sizeof(*inputbuffer));
    if (inputbuffer == NULL)
    {
        printf("Unable to allocate input buffer\n");
        exit(EXIT_FAILURE);
    }
    inputbuffer->buffer = NULL;
    inputbuffer->buffer_length = 0;
    inputbuffer->input_length = 0;
    return inputbuffer;
}
void print_prompt()
{
    printf("db >");
    fflush(stdout);
}
bool read_input(Inputbuffer* inputbuffer)
{
    ssize_t bytes_read = getline(&(inputbuffer->buffer), &(inputbuffer->buffer_length), stdin);
    if (bytes_read == -1)
    {
        return false;
    }

    inputbuffer->input_length = (size_t)bytes_read;
    if (bytes_read > 0 && inputbuffer->buffer[bytes_read - 1] == '\n')
    {
        inputbuffer->buffer[bytes_read - 1] = '\0';
        inputbuffer->input_length--;
    }
    return true;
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
        db_close(table);
        exit(EXIT_SUCCESS);
    }
    else
    {
        return META_COMMAND_UNRECOGNIZED_COMMAND;
    }
}

PrepareResult prepare_insert(Inputbuffer* inputbuffer, Statement* statement)
{
    statement->type = STATEMENT_INSERT;
    char* keyword = strtok(inputbuffer->buffer, " ");
    char* id_string = strtok(NULL, " ");
    char* username = strtok(NULL, " ");
    char* email = strtok(NULL, " ");
    if (keyword == NULL || id_string == NULL ||
        username == NULL || email == NULL)
    {
        return PREPARE_SYNTAX_ERROR;
    }
    int id = atoi(id_string);
    if (id<0)
    {
        return PREPARE_NEGATIVE_ID;
    }
    if (strlen(username)>COLUMN_USERNAME_SIZE)
    {
        return PREPARE_STRING_TOO_LONG;
    }
    if (strlen(email)>COLUMN_EMAIL_SIZE)
    {
        return PREPARE_STRING_TOO_LONG;
    }
    statement->row_to_insert.id = id;
    strcpy(statement->row_to_insert.username, username);
    strcpy(statement->row_to_insert.email, email);
    return PREPARE_SUCCESS;
}

PrepareResult prepare_statement(Inputbuffer* inputbuffer, Statement* statement)
{
    if (strncmp(inputbuffer->buffer, "INSERT",6) == 0)
    {
        return prepare_insert(inputbuffer, statement);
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
    if (argc < 2)
    {
        printf("Must supply a database file name\n");
        exit(EXIT_FAILURE);
    }
    char* db_filename = argv[1];
    Table* table = db_open(db_filename);
    Inputbuffer* inputbuffer = new_inputbuffer();
    while (true)
    {
        print_prompt();
        if (!read_input(inputbuffer))
        {
            close_inputbuffer(inputbuffer);
            db_close(table);
            return EXIT_SUCCESS;
        }
        if (inputbuffer->buffer[0] == '.')
        {
            switch (dometacommand(inputbuffer, table))
            {
                case (META_COMMAND_SUCCESS):
                    continue;
                case (META_COMMAND_UNRECOGNIZED_COMMAND):
                    printf("Unrecognized command `%s'\n", inputbuffer->buffer);
                    continue;
            }
        }

        Statement statement;
        switch (prepare_statement(inputbuffer, &statement))
        {
        case(PREPARE_SUCCESS):
            break;
        case(PREPARE_NEGATIVE_ID):
            printf("Negative id\n");
            continue;
        case(PREPARE_UNRECOGNIZED_STATEMENT):
            printf("Unrecognized command `%s'\n", inputbuffer->buffer);
            continue;
        case PREPARE_SYNTAX_ERROR:
            printf("This is a syntax error on command `%s'\n", inputbuffer->buffer);
            continue;
        case PREPARE_STRING_TOO_LONG:
            printf("String too long\n");
            continue;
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


