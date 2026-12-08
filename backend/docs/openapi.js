// OpenAPI 3.0 description of the Personal Details API.
// Served as JSON at /api-docs.json and rendered with Swagger UI at /api-docs.
// Responses mirror what the controllers and middleware send today.

const { version } = require('../package.json');

const errorResponse = (description, message, withErrors = false) => ({
  description,
  content: {
    'application/json': {
      schema: { $ref: '#/components/schemas/ErrorResponse' },
      example: withErrors
        ? { success: false, message, errors: { _errors: [], fullName: { _errors: [message] } } }
        : { success: false, message },
    },
  },
});

const employeeIdParam = {
  name: 'id',
  in: 'path',
  required: true,
  description: 'MongoDB ObjectId of the employee. Values that are not a valid ObjectId get a 400.',
  schema: { type: 'string', example: '665f1c2b9e1d4a0012ab34cd' },
};

const rateLimited = errorResponse(
  'Rate limit exceeded: more than 100 requests from one IP within 15 minutes.',
  'Too many requests, please try again later.'
);
const forbiddenOrigin = errorResponse(
  'Browser request from an origin that is not listed in CLIENT_URL.',
  'CORS: Origin not allowed'
);
const serverError = errorResponse(
  'Unexpected server error. The message is hidden when NODE_ENV is production.',
  'Internal Server Error'
);
const invalidId = errorResponse('The :id path parameter is not a valid ObjectId.', 'Invalid employee ID format');
const notFound = errorResponse('No employee matches the given ID.', 'Employee not found');
const validationFailed = errorResponse(
  'The body is not valid JSON, or it failed validation. `message` joins all field messages; `errors` gives details per field. Limits checked only by the database model (for example a 100-character fullName) return a 400 with `message` and no `errors`.',
  'Full name must contain only letters and spaces (no numbers or special characters)',
  true
);
const duplicateKey = errorResponse(
  'A unique field (employeeId or email) already exists.',
  'employeeId already exists'
);
const payloadTooLarge = errorResponse(
  'The JSON body is larger than 10 kB.',
  'request entity too large'
);

const employeeWriteBodyRequired = {
  required: true,
  content: { 'application/json': { schema: { $ref: '#/components/schemas/EmployeeInput' } } },
};

const apiErrorResponses = {
  403: forbiddenOrigin,
  429: rateLimited,
  500: serverError,
};

const spec = {
  openapi: '3.0.3',
  info: {
    title: 'Personal Details API',
    version,
    description:
      'REST API for the HR Personal Details system. Employees are stored in the MongoDB `HR` collection. ' +
      'No authentication is required. All `/api/employees` routes are rate limited to 100 requests per 15 minutes per IP. ' +
      'When NODE_ENV is production, messages from unexpected errors (for example a 413 or a malformed-JSON 400) are replaced by `Internal Server Error`. ' +
      'Messages that the controllers and validator set explicitly are not affected.',
  },
  servers: [{ url: '/', description: 'Same origin as this documentation' }],
  security: [],
  tags: [
    { name: 'System', description: 'Service status' },
    { name: 'Employees', description: 'Create, read, update and delete employee records' },
  ],
  paths: {
    '/': {
      get: {
        tags: ['System'],
        summary: 'Health check',
        operationId: 'getHealth',
        responses: {
          200: {
            description: 'The API is running.',
            content: {
              'application/json': {
                schema: { $ref: '#/components/schemas/HealthResponse' },
                example: { success: true, message: 'Personal Details API is running.' },
              },
            },
          },
        },
      },
    },
    '/api/employees': {
      get: {
        tags: ['Employees'],
        summary: 'List employees (paginated)',
        description: 'Returns employees newest first (`createdAt` descending).',
        operationId: 'listEmployees',
        parameters: [
          {
            name: 'page',
            in: 'query',
            required: false,
            description: 'Page number. Values below 1 or not numeric become 1 (no 400 is returned).',
            schema: { type: 'integer', default: 1 },
          },
          {
            name: 'limit',
            in: 'query',
            required: false,
            description:
              'Items per page. Not numeric becomes 50; values above 100 are capped at 100 (no 400 is returned). ' +
              'Negative values are not rejected: a negative limit with page 2 or later returns 500 (known issue, not changed).',
            schema: { type: 'integer', default: 50 },
          },
        ],
        responses: {
          200: {
            description: 'A page of employees.',
            content: {
              'application/json': {
                schema: { $ref: '#/components/schemas/EmployeeList' },
              },
            },
          },
          ...apiErrorResponses,
        },
      },
      post: {
        tags: ['Employees'],
        summary: 'Create an employee',
        description:
          'Validates the body with the Zod schema and keeps only the known fields. ' +
          'Unknown fields are ignored. `fullName`, `employeeId`, `email` and `phone` are required.',
        operationId: 'createEmployee',
        requestBody: employeeWriteBodyRequired,
        responses: {
          201: {
            description: 'Employee created.',
            content: {
              'application/json': {
                schema: { $ref: '#/components/schemas/EmployeeMutationResponse' },
              },
            },
          },
          400: validationFailed,
          409: duplicateKey,
          413: payloadTooLarge,
          ...apiErrorResponses,
        },
      },
    },
    '/api/employees/{id}': {
      parameters: [employeeIdParam],
      get: {
        tags: ['Employees'],
        summary: 'Get an employee by ID',
        operationId: 'getEmployeeById',
        responses: {
          200: {
            description: 'The employee.',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  required: ['success', 'data'],
                  properties: {
                    success: { type: 'boolean', example: true },
                    data: { $ref: '#/components/schemas/Employee' },
                  },
                },
              },
            },
          },
          400: invalidId,
          404: notFound,
          ...apiErrorResponses,
        },
      },
      put: {
        tags: ['Employees'],
        summary: 'Update an employee',
        description:
          'Replaces the stored values of the whitelisted fields with the validated body. ' +
          'The body must pass the same validation as create.',
        operationId: 'updateEmployee',
        requestBody: employeeWriteBodyRequired,
        responses: {
          200: {
            description: 'Employee updated.',
            content: {
              'application/json': {
                schema: { $ref: '#/components/schemas/EmployeeMutationResponse' },
              },
            },
          },
          400: {
            ...validationFailed,
            description: 'The ID is not a valid ObjectId (`Invalid employee ID format`), or the body failed validation (see `errors`).',
          },
          404: notFound,
          409: duplicateKey,
          413: payloadTooLarge,
          ...apiErrorResponses,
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
                schema: { $ref: '#/components/schemas/SuccessMessage' },
                example: { success: true, message: 'Employee deleted successfully' },
              },
            },
          },
          400: invalidId,
          404: notFound,
          ...apiErrorResponses,
        },
      },
    },
  },
  components: {
    schemas: {
      HealthResponse: {
        type: 'object',
        required: ['success', 'message'],
        properties: {
          success: { type: 'boolean', example: true },
          message: { type: 'string', example: 'Personal Details API is running.' },
        },
      },
      SuccessMessage: {
        type: 'object',
        required: ['success', 'message'],
        properties: {
          success: { type: 'boolean', example: true },
          message: { type: 'string' },
        },
      },
      ErrorResponse: {
        type: 'object',
        required: ['success', 'message'],
        properties: {
          success: { type: 'boolean', example: false },
          message: { type: 'string' },
          errors: {
            type: 'object',
            description: 'Present only on validation errors (400 from the body validator).',
            additionalProperties: true,
          },
        },
      },
      EmployeeInput: {
        type: 'object',
        required: ['fullName', 'employeeId', 'email', 'phone'],
        properties: {
          fullName: {
            type: 'string',
            maxLength: 100,
            pattern: '^[A-Za-z\\s]+$',
            description: 'Letters and spaces only. Leading and trailing spaces are trimmed.',
            example: 'Naveen Kumar',
          },
          employeeId: {
            type: 'string',
            maxLength: 20,
            pattern: '^EMP\\d+$',
            description: 'Starts with EMP followed by digits. Must be unique.',
            example: 'EMP101',
          },
          email: {
            type: 'string',
            format: 'email',
            maxLength: 150,
            description:
              'Must end with @snsgroups.com. Case-insensitive on input and stored in lowercase. Must be unique.',
            example: 'naveen@snsgroups.com',
          },
          phone: {
            type: 'string',
            pattern: '^\\d{10}$',
            description: 'Exactly 10 digits.',
            example: '9876543210',
          },
          dateOfBirth: { type: 'string', nullable: true, description: 'Date string, for example 1990-05-15.' },
          gender: { type: 'string', nullable: true, enum: ['Male', 'Female', 'Other', null] },
          address: { type: 'string', nullable: true, maxLength: 500 },
          department: {
            type: 'string',
            nullable: true,
            enum: ['IT', 'HR', 'Finance', 'Marketing', 'Operations', 'Sales', 'Admin', 'Other', null],
          },
          position: { type: 'string', nullable: true, maxLength: 100 },
          joinDate: { type: 'string', nullable: true, description: 'Date string, for example 2020-01-10.' },
        },
      },
      Employee: {
        type: 'object',
        required: ['_id', 'fullName', 'employeeId', 'email', 'phone'],
        properties: {
          _id: { type: 'string', example: '665f1c2b9e1d4a0012ab34cd' },
          fullName: { type: 'string' },
          employeeId: { type: 'string' },
          email: { type: 'string' },
          phone: { type: 'string' },
          dateOfBirth: { type: 'string', format: 'date-time', nullable: true },
          gender: { type: 'string', nullable: true },
          address: { type: 'string', nullable: true },
          department: { type: 'string', nullable: true },
          position: { type: 'string', nullable: true },
          joinDate: { type: 'string', format: 'date-time', nullable: true },
          createdAt: { type: 'string', format: 'date-time' },
          updatedAt: { type: 'string', format: 'date-time' },
          __v: { type: 'integer' },
        },
      },
      EmployeeList: {
        type: 'object',
        required: ['success', 'count', 'total', 'page', 'pages', 'data'],
        properties: {
          success: { type: 'boolean', example: true },
          count: { type: 'integer', description: 'Number of items in this page.' },
          total: { type: 'integer', description: 'Number of employees in the collection.' },
          page: { type: 'integer' },
          pages: { type: 'integer' },
          data: { type: 'array', items: { $ref: '#/components/schemas/Employee' } },
        },
      },
      EmployeeMutationResponse: {
        type: 'object',
        required: ['success', 'message', 'data'],
        properties: {
          success: { type: 'boolean', example: true },
          message: { type: 'string', example: 'Employee created successfully' },
          data: { $ref: '#/components/schemas/Employee' },
        },
      },
    },
  },
};

module.exports = spec;
