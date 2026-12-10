// OpenAPI 3.0 description of the Personal Details API.
// Served as JSON at /api-docs.json and rendered by Swagger UI at /api-docs.

const DEPARTMENTS = ['IT', 'HR', 'Finance', 'Marketing', 'Operations', 'Sales', 'Admin', 'Other'];
const GENDERS = ['Male', 'Female', 'Other'];

const errorResponse = (description) => ({
  description,
  content: { 'application/json': { schema: { $ref: '#/components/schemas/Error' } } },
});

const idParam = {
  name: 'id',
  in: 'path',
  required: true,
  description: 'MongoDB ObjectId of the employee (24 hex characters).',
  schema: { type: 'string', example: '665f1c2e9b1d4a0012ab34cd' },
};

const rateLimited = { $ref: '#/components/responses/TooManyRequests' };

const spec = {
  openapi: '3.0.3',
  info: {
    title: 'Personal Details API',
    version: '1.0.0',
    description:
      'REST API for the HR Personal Details system. Employee records are stored in MongoDB. ' +
      'Requests to /api are limited to 100 per 15 minutes per IP address.',
  },
  servers: [{ url: '/', description: 'This server' }],
  tags: [
    { name: 'Health', description: 'Service status' },
    { name: 'Employees', description: 'Employee personal details' },
  ],
  paths: {
    '/': {
      get: {
        tags: ['Health'],
        summary: 'Health check',
        operationId: 'getHealth',
        responses: {
          200: {
            description: 'The API is running.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    success: { type: 'boolean', example: true },
                    message: { type: 'string', example: 'Personal Details API is running.' },
                  },
                },
              },
            },
          },
        },
      },
    },
    '/api/employees': {
      get: {
        tags: ['Employees'],
        summary: 'List employees',
        description: 'Returns one page of employees, newest first.',
        operationId: 'listEmployees',
        parameters: [
          {
            name: 'page',
            in: 'query',
            required: false,
            description: 'Page number, starting at 1. Values below 1 or not numeric are treated as 1.',
            schema: { type: 'integer', minimum: 1, default: 1 },
          },
          {
            name: 'limit',
            in: 'query',
            required: false,
            description: 'Number of employees per page. Maximum 100. Missing or not numeric values use 50.',
            schema: { type: 'integer', minimum: 1, maximum: 100, default: 50 },
          },
        ],
        responses: {
          200: {
            description: 'A page of employees.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    success: { type: 'boolean', example: true },
                    count: { type: 'integer', description: 'Number of employees in this page.' },
                    total: { type: 'integer', description: 'Number of employees in the collection.' },
                    page: { type: 'integer' },
                    pages: { type: 'integer', description: 'Total number of pages.' },
                    data: { type: 'array', items: { $ref: '#/components/schemas/Employee' } },
                  },
                },
              },
            },
          },
          429: rateLimited,
          500: errorResponse('Unexpected server error.'),
        },
      },
      post: {
        tags: ['Employees'],
        summary: 'Create an employee',
        description:
          'Creates an employee. Only the fields in EmployeeInput are stored; other fields are ignored.',
        operationId: 'createEmployee',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/EmployeeInput' } } },
        },
        responses: {
          201: {
            description: 'Employee created.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    success: { type: 'boolean', example: true },
                    message: { type: 'string', example: 'Employee created successfully' },
                    data: { $ref: '#/components/schemas/Employee' },
                  },
                },
              },
            },
          },
          400: errorResponse('Validation failed (see the message and the errors object), or the body is not valid JSON.'),
          409: errorResponse('A unique field (employeeId or email) already exists. The message names the field.'),
          413: errorResponse('Request body larger than 10kb.'),
          429: rateLimited,
          500: errorResponse('Unexpected server error.'),
        },
      },
    },
    '/api/employees/{id}': {
      parameters: [idParam],
      get: {
        tags: ['Employees'],
        summary: 'Get an employee',
        operationId: 'getEmployeeById',
        responses: {
          200: {
            description: 'The employee.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    success: { type: 'boolean', example: true },
                    data: { $ref: '#/components/schemas/Employee' },
                  },
                },
              },
            },
          },
          400: errorResponse('Invalid employee ID format.'),
          404: errorResponse('Employee not found.'),
          429: rateLimited,
          500: errorResponse('Unexpected server error.'),
        },
      },
      put: {
        tags: ['Employees'],
        summary: 'Update an employee',
        description:
          'Replaces the employee with the given values. The body is validated with the same rules as ' +
          'create, so all required fields must be sent.',
        operationId: 'updateEmployee',
        requestBody: {
          required: true,
          content: { 'application/json': { schema: { $ref: '#/components/schemas/EmployeeInput' } } },
        },
        responses: {
          200: {
            description: 'Employee updated.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    success: { type: 'boolean', example: true },
                    message: { type: 'string', example: 'Employee updated successfully' },
                    data: { $ref: '#/components/schemas/Employee' },
                  },
                },
              },
            },
          },
          400: errorResponse('Validation failed, the body is not valid JSON, or the ID format is invalid.'),
          404: errorResponse('Employee not found.'),
          409: errorResponse('A unique field (employeeId or email) already exists. The message names the field.'),
          413: errorResponse('Request body larger than 10kb.'),
          429: rateLimited,
          500: errorResponse('Unexpected server error.'),
        },
      },
      delete: {
        tags: ['Employees'],
        summary: 'Delete an employee',
        operationId: 'deleteEmployee',
        responses: {
          200: {
            description: 'Employee deleted.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    success: { type: 'boolean', example: true },
                    message: { type: 'string', example: 'Employee deleted successfully' },
                  },
                },
              },
            },
          },
          400: errorResponse('Invalid employee ID format.'),
          404: errorResponse('Employee not found.'),
          429: rateLimited,
          500: errorResponse('Unexpected server error.'),
        },
      },
    },
  },
  components: {
    schemas: {
      EmployeeInput: {
        type: 'object',
        required: ['fullName', 'employeeId', 'email', 'phone'],
        properties: {
          fullName: {
            type: 'string',
            pattern: '^[A-Za-z\\s]+$',
            maxLength: 100,
            description: 'Letters and spaces only. Surrounding spaces are removed.',
            example: 'Asha Kumar',
          },
          employeeId: {
            type: 'string',
            pattern: '^EMP\\d+$',
            maxLength: 20,
            description: 'Starts with capital EMP followed by digits.',
            example: 'EMP001',
          },
          email: {
            type: 'string',
            pattern: '^[a-z0-9._%+-]+@snsgroups\\.com$',
            maxLength: 150,
            description: 'Must end with @snsgroups.com. Stored in lowercase.',
            example: 'asha.kumar@snsgroups.com',
          },
          phone: {
            type: 'string',
            pattern: '^\\d{10}$',
            maxLength: 10,
            description: 'Exactly 10 digits.',
            example: '9876543210',
          },
          dateOfBirth: { type: 'string', nullable: true, description: 'Date string, e.g. 1990-05-14.' },
          gender: {
            type: 'string',
            nullable: true,
            enum: GENDERS,
            description: 'Omit the field or send null when unknown. An empty string is rejected with 400 by the database model.',
          },
          address: { type: 'string', nullable: true, maxLength: 500 },
          department: {
            type: 'string',
            nullable: true,
            enum: DEPARTMENTS,
            description: 'Omit the field or send null when unknown. An empty string is rejected with 400 by the database model.',
          },
          position: { type: 'string', nullable: true, maxLength: 100 },
          joinDate: { type: 'string', nullable: true, description: 'Date string, e.g. 2024-01-15.' },
        },
      },
      Employee: {
        type: 'object',
        properties: {
          _id: { type: 'string', example: '665f1c2e9b1d4a0012ab34cd' },
          fullName: { type: 'string' },
          employeeId: { type: 'string' },
          email: { type: 'string' },
          phone: { type: 'string' },
          dateOfBirth: { type: 'string', format: 'date-time', nullable: true },
          gender: { type: 'string', nullable: true, enum: GENDERS },
          address: { type: 'string', nullable: true },
          department: { type: 'string', nullable: true, enum: DEPARTMENTS },
          position: { type: 'string', nullable: true },
          joinDate: { type: 'string', format: 'date-time', nullable: true },
          createdAt: { type: 'string', format: 'date-time' },
          updatedAt: { type: 'string', format: 'date-time' },
          __v: { type: 'integer' },
        },
      },
      Error: {
        type: 'object',
        properties: {
          success: { type: 'boolean', example: false },
          message: { type: 'string', example: 'Employee not found' },
          errors: {
            type: 'object',
            description: 'Only on validation errors: the Zod error tree.',
            additionalProperties: true,
          },
        },
      },
    },
    responses: {
      TooManyRequests: {
        description: 'More than 100 requests to /api from this IP in 15 minutes.',
        content: {
          'application/json': {
            schema: {
              type: 'object',
              properties: {
                success: { type: 'boolean', example: false },
                message: { type: 'string', example: 'Too many requests, please try again later.' },
              },
            },
          },
        },
      },
    },
  },
};

module.exports = spec;
